#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
#
# This file is part of Encre Agent.
# The Encre Agent project belongs to the Dunimd Team.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# You may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
#
# DISCLAIMER: Users must comply with applicable AI regulations.
# Non-compliance may result in service termination or legal liability.

"""
Voice channel connection, playback, listening, and mixing for Discord.
"""

from __future__ import annotations

import asyncio
import discord
import json
import os
import struct
import subprocess
import threading
import time
from collections import defaultdict
from encre.pluginapi.fs import makedirs, remove, temp_dir, temp_file
from typing import Any, Dict, Optional
from ._common import logger


class VoiceReceiver:
    """Captures and decodes voice audio from a Discord voice channel.

    Attaches to a VoiceClient's socket listener, decrypts RTP packets
    (NaCl transport + DAVE E2EE), decodes Opus to PCM, and buffers
    per-user audio. A polling loop detects silence and delivers
    completed utterances via a callback.
    """

    SILENCE_THRESHOLD = 1.5  # seconds of silence before an utterance ends
    MIN_SPEECH_DURATION = 0.5  # minimum seconds of audio to process (skip noise)
    SAMPLE_RATE = 48000  # Discord's native sample rate
    CHANNELS = 2  # Discord sends stereo audio

    def __init__(self, voice_client, allowed_user_ids: set = None):
        """Attach the receiver's state to a live voice connection.

        No sockets are wired up here; :meth:`start` reads the transport secret,
        the DAVE session and the bot SSRC off the connection and installs the
        packet listener. This split lets callers construct the receiver
        before the voice handshake completes.

        Args:
            voice_client: Connected ``discord.VoiceClient`` to tap packets
                from.
            allowed_user_ids: Optional allowlist of user id strings used when
                inferring an unmapped SSRC for a channel with a single
                candidate member.

        Returns:
            None.
        """
        self._vc = voice_client
        self._allowed_user_ids = allowed_user_ids or set()
        self._running = False

        # Decryption state
        self._secret_key: Optional[bytes] = None
        self._dave_session = None
        self._bot_ssrc: int = 0

        # SSRC -> user_id mapping (populated from SPEAKING events)
        self._ssrc_to_user: Dict[int, int] = {}
        self._lock = threading.Lock()

        # Per-user audio buffers
        self._buffers: Dict[int, bytearray] = defaultdict(bytearray)
        self._last_packet_time: Dict[int, float] = {}

        # Opus decoder per SSRC (each user needs own decoder state)
        self._decoders: Dict[int, object] = {}

        # Pause flag: don't capture while bot is playing TTS
        self._paused = False

        # Debug logging counter (instance-level to avoid cross-instance races)
        self._packet_debug_count = 0

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def start(self):
        """Start listening for voice packets.

        Pulls the voice secret key, DAVE session and bot SSRC off the live
        connection, installs the SPEAKING hook and the packet listener, and
        flips the running flag. No-op safety is left to the caller, which
        should only call this once the voice handshake has completed.

        Returns:
            None.
        """
        conn = self._vc._connection
        self._secret_key = bytes(conn.secret_key)
        self._dave_session = conn.dave_session
        self._bot_ssrc = conn.ssrc

        self._install_speaking_hook(conn)
        conn.add_socket_listener(self._on_packet)
        self._running = True
        logger.info("VoiceReceiver started (bot_ssrc=%d)", self._bot_ssrc)

    def stop(self):
        """Stop listening and clean up.

        Removes the packet listener, clears every per-user buffer/mapping and
        drops the decoder cache so a later :meth:`start` on a fresh connection
        begins from a clean state.

        Returns:
            None.
        """
        self._running = False
        try:
            self._vc._connection.remove_socket_listener(self._on_packet)
        except Exception:
            pass
        with self._lock:
            self._buffers.clear()
            self._last_packet_time.clear()
            self._decoders.clear()
            self._ssrc_to_user.clear()
        logger.info("VoiceReceiver stopped")

    def pause(self):
        """Suspend inbound capture without tearing down the listener.

        Used by the one-shot playback path so the bot does not transcribe its
        own TTS. Cheap and reversible: :meth:`resume` clears the flag and
        buffered packets keep their per-SSRC timestamps.

        Returns:
            None.
        """
        self._paused = True

    def resume(self):
        """Re-enable inbound capture after :meth:`pause` has suspended it.

        Returns:
            None.
        """
        self._paused = False

    # ------------------------------------------------------------------
    # SSRC to user_id mapping, driven by SPEAKING opcode events
    # ------------------------------------------------------------------

    def map_ssrc(self, ssrc: int, user_id: int):
        """Associate an RTP source with a Discord user id under the buffer lock.

        Called from the ``SPEAKING`` opcode hook and from the sole-member
        inference path. Written under the same lock the packet handler and
        silence scanner hold, so a mapping cannot be lost between decode and
        delivery.

        Args:
            ssrc: RTP source identifier from the voice channel.
            user_id: Numeric Discord user id that owns the source.

        Returns:
            None.
        """
        with self._lock:
            self._ssrc_to_user[ssrc] = user_id

    def _install_speaking_hook(self, conn):
        """Wrap the voice websocket hook to capture SPEAKING events (op 5).

        VoiceConnectionState stores the hook as ``conn.hook`` (public attr).
        It is passed to DiscordVoiceWebSocket on each (re)connect, so the hook
        is wrapped on the VoiceConnectionState level AND on the current live
        websocket instance.

        Args:
            conn: Live voice connection whose hook is replaced.

        Returns:
            None.
        """
        original_hook = conn.hook
        receiver_self = self

        async def wrapped_hook(ws, msg):
            """Capture SPEAKING opcodes, then forward the frame to discord.py.

            Closure installed as the voice websocket hook. It intercepts only
            opcode 5 payloads to build the SSRC-to-user map, and always
            forwards the original message so discord.py's own state machine
            keeps working unchanged.

            Args:
                ws: Voice websocket the frame arrived on.
                msg: Decoded websocket payload, usually a dict with ``op`` and
                    ``d`` keys.

            Returns:
                None.
            """
            if isinstance(msg, dict) and msg.get("op") == 5:
                data = msg.get("d", {})
                ssrc = data.get("ssrc")
                user_id = data.get("user_id")
                if ssrc and user_id:
                    logger.info("SPEAKING event: ssrc=%d -> user=%s", ssrc, user_id)
                    receiver_self.map_ssrc(int(ssrc), int(user_id))
            if original_hook:
                await original_hook(ws, msg)

        # Apply on the connection state so future reconnects inherit the hook
        conn.hook = wrapped_hook
        # Apply on the current live websocket so it takes effect immediately
        try:
            from discord.utils import MISSING

            if hasattr(conn, "ws") and conn.ws is not MISSING:
                conn.ws._hook = wrapped_hook
                logger.info("Speaking hook installed on live websocket")
        except Exception as e:
            logger.warning("Could not install hook on live ws: %s", e)

    # ------------------------------------------------------------------
    # Packet handler (runs on the SocketReader thread)
    # ------------------------------------------------------------------

    def _on_packet(self, data: bytes):
        """Handle one raw UDP voice packet from the SocketReader thread.

        Runs on discord.py's UDP reader thread, not the event loop, so it must
        not await and must keep every shared structure access under
        :attr:`_lock`. The packet travels through these stages in order:

        1. Drop when the receiver is stopped or paused.
        2. Validate the RTP header: version must be 2 (top two bits of byte 0)
           and the payload type must be 0x78 for voice; anything else is a
           non-voice or control packet.
        3. Parse ``seq``, ``timestamp`` and ``ssrc`` from the fixed 12-byte
           prefix and drop the bot's own SSRC so TTS never feeds back into
           transcription.
        4. Compute the dynamic header size, since the CSRC count, extension
           bit and padding bit change the header length.
        5. Decrypt the NaCl transport layer with the voice secret key, using
           the header as associated data and the trailing four bytes as the
           nonce prefix.
        6. Skip encrypted extension data, then strip RFC 3550 payload padding
           when the P bit is set.
        7. Apply the DAVE end-to-end decryption pass for the SSRC's user when a
           DAVE session and a known user exist.
        8. Decode opus to PCM with a per-SSRC decoder and append to that user's
           buffer.

        Any stage that fails drops the single packet and returns; the receiver
        must survive arbitrary bad input because it is fed directly from the
        network.

        Args:
            data: Raw UDP payload, RTP-framed.

        Returns:
            None.
        """
        if not self._running or self._paused:
            return

        # Log the first few raw packets to aid debugging
        self._packet_debug_count += 1
        if self._packet_debug_count <= 5:
            logger.debug(
                "Raw UDP packet: len=%d, first_bytes=%s",
                len(data),
                data[:4].hex() if len(data) >= 4 else "short",
            )

        if len(data) < 16:
            return

        # RTP version check: top 2 bits must be 10 (version 2).
        # Lower bits may vary (padding, extension, CSRC count).
        # Payload type (byte 1 lower 7 bits) = 0x78 (120) for voice.
        if (data[0] >> 6) != 2 or (data[1] & 0x7F) != 0x78:
            if self._packet_debug_count <= 5:
                logger.debug("Skipped non-RTP: byte0=0x%02x byte1=0x%02x", data[0], data[1])
            return

        first_byte = data[0]
        _, _, seq, timestamp, ssrc = struct.unpack_from(">BBHII", data, 0)

        # Skip the bot's own audio so TTS never feeds back into transcription
        if ssrc == self._bot_ssrc:
            return

        # Calculate dynamic RTP header size (RFC 9335 / rtpsize mode)
        cc = first_byte & 0x0F  # CSRC count
        has_extension = bool(first_byte & 0x10)  # extension bit
        has_padding = bool(first_byte & 0x20)  # padding bit (RFC 3550 §5.1)
        header_size = 12 + (4 * cc) + (4 if has_extension else 0)

        if len(data) < header_size + 4:  # need at least header + nonce
            return

        # Read the extension length from the preamble, for skipping after decrypt
        ext_data_len = 0
        if has_extension:
            ext_preamble_offset = 12 + (4 * cc)
            ext_words = struct.unpack_from(">H", data, ext_preamble_offset + 2)[0]
            ext_data_len = ext_words * 4

        if self._packet_debug_count <= 10:
            with self._lock:
                known_user = self._ssrc_to_user.get(ssrc, "unknown")
            logger.debug(
                "RTP packet: ssrc=%d, seq=%d, user=%s, hdr=%d, ext_data=%d",
                ssrc,
                seq,
                known_user,
                header_size,
                ext_data_len,
            )

        header = bytes(data[:header_size])
        payload_with_nonce = data[header_size:]

        # --- NaCl transport decrypt (aead_xchacha20_poly1305_rtpsize) ---
        if len(payload_with_nonce) < 4:
            return
        nonce = bytearray(24)
        nonce[:4] = payload_with_nonce[-4:]
        encrypted = bytes(payload_with_nonce[:-4])

        try:
            import nacl.secret  # noqa: E402 — delayed import, only in voice path

            box = nacl.secret.Aead(self._secret_key)
            decrypted = box.decrypt(encrypted, header, bytes(nonce))
        except Exception as e:
            if self._packet_debug_count <= 10:
                logger.warning("NaCl decrypt failed: %s (hdr=%d, enc=%d)", e, header_size, len(encrypted))
            return

        # Skip encrypted extension data to reach the actual opus payload
        if ext_data_len and len(decrypted) > ext_data_len:
            decrypted = decrypted[ext_data_len:]

        # --- Strip RTP padding (RFC 3550 §5.1) ---
        # When the P bit is set, the last payload byte holds the count of
        # trailing padding bytes (including itself) that must be removed
        # before further processing. Skipping this passes padding-contaminated
        # bytes into DAVE/Opus and corrupts inbound audio.
        if has_padding:
            if not decrypted:
                if self._packet_debug_count <= 10:
                    logger.warning(
                        "RTP padding bit set but no payload (ssrc=%d)",
                        ssrc,
                    )
                return
            pad_len = decrypted[-1]
            if pad_len == 0 or pad_len > len(decrypted):
                if self._packet_debug_count <= 10:
                    logger.warning(
                        "Invalid RTP padding length %d for payload size %d (ssrc=%d)",
                        pad_len,
                        len(decrypted),
                        ssrc,
                    )
                return
            decrypted = decrypted[:-pad_len]
            if not decrypted:
                # Padding consumed the entire payload — nothing to decode
                return

        # --- DAVE E2EE decrypt ---
        if self._dave_session:
            with self._lock:
                user_id = self._ssrc_to_user.get(ssrc, 0)
            if user_id:
                try:
                    import davey

                    decrypted = self._dave_session.decrypt(user_id, davey.MediaType.audio, decrypted)
                except Exception as e:
                    # Unencrypted passthrough — use NaCl-decrypted data as-is
                    if "Unencrypted" not in str(e):
                        if self._packet_debug_count <= 10:
                            logger.warning("DAVE decrypt failed for ssrc=%d: %s", ssrc, e)
                        return
            # If SSRC unknown (no SPEAKING event yet), skip DAVE and try
            # Opus decode directly — audio may be in passthrough mode.
            # Buffer will get a user_id when SPEAKING event arrives later.

        # --- Opus decode -> PCM ---
        try:
            if ssrc not in self._decoders:
                self._decoders[ssrc] = discord.opus.Decoder()
            pcm = self._decoders[ssrc].decode(decrypted)
            with self._lock:
                self._buffers[ssrc].extend(pcm)
                self._last_packet_time[ssrc] = time.monotonic()
        except Exception as e:
            with self._lock:
                self._decoders.pop(ssrc, None)
            logger.debug(
                "Opus decode error for SSRC %s; reset decoder: %s",
                ssrc,
                e,
            )
            return

    # ------------------------------------------------------------------
    # Silence detection
    # ------------------------------------------------------------------

    def _infer_user_for_ssrc(self, ssrc: int) -> int:
        """Try to infer user_id for an unmapped SSRC.

        When the bot rejoins a voice channel, Discord may not resend
        SPEAKING events for users already speaking. If exactly one
        allowed user is in the channel, map the SSRC to them.

        Args:
            ssrc: RTP source identifier to resolve.

        Returns:
            int: Inferred user id, or 0 when inference is not possible.
        """
        try:
            channel = self._vc.channel
            if not channel:
                return 0
            bot_id = self._vc.user.id if self._vc.user else 0
            allowed = self._allowed_user_ids
            candidates = [m.id for m in channel.members if m.id != bot_id and (not allowed or str(m.id) in allowed)]
            if len(candidates) == 1:
                uid = candidates[0]
                self._ssrc_to_user[ssrc] = uid
                logger.info("Auto-mapped ssrc=%d -> user=%d (sole allowed member)", ssrc, uid)
                return uid
        except Exception:
            pass
        return 0

    def check_silence(self) -> list:
        """Return list of (user_id, pcm_bytes) for completed utterances.

        Scans every per-SSRC buffer; a buffer is emitted when it has been
        silent for at least :attr:`SILENCE_THRESHOLD` seconds and holds at
        least :attr:`MIN_SPEECH_DURATION` of audio. Buffers that stay silent
        twice as long without a resolvable user are discarded rather than
        delivered.

        Returns:
            list: Completed ``(user_id, pcm_bytes)`` tuples for this scan.
        """
        now = time.monotonic()
        completed = []

        with self._lock:
            ssrc_user_map = dict(self._ssrc_to_user)
            ssrc_list = list(self._buffers.keys())

            for ssrc in ssrc_list:
                last_time = self._last_packet_time.get(ssrc, now)
                silence_duration = now - last_time
                buf = self._buffers[ssrc]
                # 48 kHz, 16-bit, stereo PCM = 192000 bytes per second
                buf_duration = len(buf) / (self.SAMPLE_RATE * self.CHANNELS * 2)

                if silence_duration >= self.SILENCE_THRESHOLD and buf_duration >= self.MIN_SPEECH_DURATION:
                    user_id = ssrc_user_map.get(ssrc, 0)
                    if not user_id:
                        # SSRC unmapped (SPEAKING event missing after a rejoin).
                        # Infer the user from the allowed members in the channel.
                        user_id = self._infer_user_for_ssrc(ssrc)
                    if user_id:
                        completed.append((user_id, bytes(buf)))
                    self._buffers[ssrc] = bytearray()
                    self._last_packet_time.pop(ssrc, None)
                elif silence_duration >= self.SILENCE_THRESHOLD * 2:
                    # Stale buffer with no resolvable user — discard it
                    self._buffers.pop(ssrc, None)
                    self._last_packet_time.pop(ssrc, None)

        return completed

    # ------------------------------------------------------------------
    # PCM -> WAV conversion (for Whisper STT)
    # ------------------------------------------------------------------

    @staticmethod
    def pcm_to_wav(pcm_data: bytes, output_path: str, src_rate: int = 48000, src_channels: int = 2):
        """Convert raw PCM to 16kHz mono WAV via ffmpeg.

        Writes *pcm_data* to a temporary raw file, runs ffmpeg to resample it
        to 16 kHz mono WAV at *output_path*, and removes the temporary file in
        a ``finally`` block.

        Args:
            pcm_data: Raw signed 16-bit little-endian PCM bytes.
            output_path: Destination ``.wav`` path.
            src_rate: Source sample rate in Hz.
            src_channels: Source channel count.
        """
        with temp_file(suffix=".pcm") as f:
            f.write(pcm_data)
            pcm_path = f.name
        try:
            from encre.pluginapi.system import windows_hide_flags

            subprocess.run(
                [
                    "ffmpeg",
                    "-y",
                    "-loglevel",
                    "error",
                    "-f",
                    "s16le",
                    "-ar",
                    str(src_rate),
                    "-ac",
                    str(src_channels),
                    "-i",
                    pcm_path,
                    "-ar",
                    "16000",
                    "-ac",
                    "1",
                    output_path,
                ],
                check=True,
                timeout=10,
                stdin=subprocess.DEVNULL,
                creationflags=windows_hide_flags(),
            )
        finally:
            try:
                remove(pcm_path)
            except OSError:
                pass


class DiscordVoiceMixin:
    """Voice connection, playback, listening, and mixer helpers."""

    def _load_voice_fx_config(self) -> Dict[str, Any]:
        """Read voice mixer / ambient / ack settings from config.yaml.

        All settings live under ``discord.voice_fx`` in config.yaml (NOT the
        .env file — these are behavioral, not secrets).  The feature is OFF by
        default; users opt in with ``discord.voice_fx.enabled: true``.

        Returns a dict with safe defaults so callers never KeyError.
        """
        defaults: Dict[str, Any] = {
            "enabled": False,  # master switch for the mixer subsystem
            "ambient_enabled": True,  # idle "thinking" bed while tools run
            "ambient_path": "",  # optional custom loop file; "" = synthesised
            "ambient_gain": 0.18,  # idle bed loudness (0..1)
            "duck_gain": 0.06,  # ambient loudness while speech plays
            "speech_gain": 1.0,  # TTS / ack loudness
            "ack_enabled": True,  # speak a short phrase before tool calls
            "ack_phrases": [
                "Let me look into that.",
                "One moment.",
                "Checking on that now.",
                "Give me a sec.",
                "On it.",
            ],
        }
        try:
            read_raw_config = lambda: {}
            cfg = read_raw_config() or {}
            fx = (cfg.get("discord") or {}).get("voice_fx") or {}
            if isinstance(fx, dict):
                for k, v in fx.items():
                    if k in defaults and v is not None:
                        defaults[k] = v
        except Exception as e:
            logger.debug("Could not load discord.voice_fx config: %s", e)
        return defaults

    def _get_ambient_pcm(self) -> Optional[bytes]:
        """Return decoded 48k/stereo/s16le PCM for the ambient idle bed.

        Uses a custom file when ``ambient_path`` is set and decodable, else a
        synthesised pad.  Cached after first build.
        """
        if self._ambient_pcm_cache is not None:
            return self._ambient_pcm_cache
        if not self._voice_fx_cfg.get("ambient_enabled"):
            return None
        from .voice_mixer import decode_to_pcm, synth_ambient_pcm

        pcm: Optional[bytes] = None
        path = (self._voice_fx_cfg.get("ambient_path") or "").strip()
        if path and os.path.isfile(path):
            pcm = decode_to_pcm(path)
            if not pcm:
                logger.warning("Ambient file %s failed to decode; using synth bed", path)
        if not pcm:
            pcm = synth_ambient_pcm()
        self._ambient_pcm_cache = pcm
        return pcm

    async def _install_voice_mixer(self, guild_id: int, vc) -> None:
        """Create a VoiceMixer, start the ambient bed, and play it on the VC.

        The mixer runs continuously for the life of the connection: one
        ``vc.play(mixer)`` call, never stopped until leave.
        """
        from .voice_mixer import VoiceMixer

        mixer = VoiceMixer(
            ambient_gain=float(self._voice_fx_cfg.get("ambient_gain", 0.18)),
            duck_gain=float(self._voice_fx_cfg.get("duck_gain", 0.06)),
            speech_gain=float(self._voice_fx_cfg.get("speech_gain", 1.0)),
        )
        ambient = await asyncio.to_thread(self._get_ambient_pcm)
        if ambient:
            mixer.set_ambient(ambient)

        def _after(error):
            """Report discord.py stream errors for the continuous mixer.

            Registered as the playback-complete callback.  It must not raise,
            because discord.py invokes it from the audio sender thread where an
            exception would silently kill the outgoing stream.

            Args:
                error: Exception that terminated the stream, or ``None`` on a
                clean stop.

            Returns:
                None.
            """
            if error:
                logger.error("Voice mixer stream error (guild=%d): %s", guild_id, error)

        if vc.is_playing():
            vc.stop()
        vc.play(mixer, after=_after)
        self._voice_mixers[guild_id] = mixer
        logger.info("Voice mixer installed (guild=%d, ambient=%s)", guild_id, bool(ambient))

    async def play_ack_in_voice(self, guild_id: int, phrase: Optional[str] = None) -> bool:
        """Speak a short acknowledgement over the ambient bed.

        Called from the gateway's tool-progress hook on the first tool call of
        a turn, so the user hears "let me look into that" before the bot goes
        quiet to work.  No-op unless the mixer is installed and acks enabled.
        """
        if not self._voice_fx_cfg.get("ack_enabled"):
            return False
        mixer = self._voice_mixers.get(guild_id)
        if mixer is None:
            return False
        if phrase is None:
            import random

            phrases = self._voice_fx_cfg.get("ack_phrases") or ["One moment."]
            phrase = random.choice(phrases)

        # Synthesise the ack via the configured TTS provider, then layer it.
        import uuid as _uuid

        audio_dir = temp_dir(prefix="encre_voice_")
        audio_path = os.path.join(
            audio_dir,
            f"ack_{_uuid.uuid4().hex[:12]}.mp3",
        )
        makedirs(audio_dir)
        try:
            text_to_speech_tool = None
            result_json = await asyncio.to_thread(text_to_speech_tool, text=phrase, output_path=audio_path)
            result = json.loads(result_json)
            actual = result.get("file_path", audio_path)
            if not result.get("success") or not os.path.isfile(actual):
                return False
            from .voice_mixer import decode_to_pcm

            pcm = await asyncio.to_thread(decode_to_pcm, actual)
            if not pcm:
                return False
            mixer.play_speech(pcm, gain=float(self._voice_fx_cfg.get("speech_gain", 1.0)))
            self._reset_voice_timeout(guild_id)
            return True
        except Exception as e:
            logger.debug("play_ack_in_voice failed: %s", e)
            return False
        finally:
            for p in {audio_path, locals().get("actual")}:
                if p and os.path.isfile(p):
                    try:
                        remove(p)
                    except OSError:
                        pass

    def voice_mixer_active(self, guild_id: int) -> bool:
        """True when a continuous mixer is installed for this guild.

        Args:
            guild_id: Guild to inspect.

        Returns:
            bool: True when the guild's voice mixer is active.
        """
        mixers = getattr(self, "_voice_mixers", None)
        return bool(mixers) and mixers.get(guild_id) is not None

    async def join_voice_channel(self, channel) -> bool:
        """Join a Discord voice channel. Returns True on success.

        Serializes per-guild join/leave with a lock, reuses an existing
        connection (moving to the target channel if it differs), and on a fresh
        join starts the voice receiver and the continuous mixer.

        Args:
            channel: Discord voice channel to join.

        Returns:
            bool: True when the bot is connected to the channel.
        """
        if not self._client:
            return False
        guild_id = channel.guild.id

        async with self._voice_locks.setdefault(guild_id, asyncio.Lock()):
            # Already connected in this guild?
            existing = self._voice_clients.get(guild_id)
            if existing and existing.is_connected():
                if existing.channel.id == channel.id:
                    self._reset_voice_timeout(guild_id)
                    return True
                await existing.move_to(channel)
                self._reset_voice_timeout(guild_id)
                return True

            vc = await channel.connect()
            self._voice_clients[guild_id] = vc
            self._reset_voice_timeout(guild_id)

            # Start voice receiver (Phase 2: listen to users)
            try:
                receiver = VoiceReceiver(vc, allowed_user_ids=self._allowed_user_ids)
                receiver.start()
                self._voice_receivers[guild_id] = receiver
                listen_task = self._spawn_task(
                    self._voice_listen_loop(guild_id),
                    name=f"discord-voice-listen-{guild_id}",
                )
                if listen_task is not None:
                    self._voice_listen_tasks[guild_id] = listen_task
            except Exception as e:
                logger.warning("Voice receiver failed to start: %s", e)

            # Phase 3: install the continuous mixer (ambient bed + ducked
            # speech). Best-effort — if it fails, play_in_voice_channel falls
            # back to the one-shot FFmpegPCMAudio playback path.
            if getattr(self, "_voice_fx_cfg", {}).get("enabled"):
                try:
                    await self._install_voice_mixer(guild_id, vc)
                except Exception as e:
                    logger.warning("Voice mixer failed to start: %s", e)

            return True

    async def leave_voice_channel(self, guild_id: int) -> None:
        """Disconnect from the voice channel in a guild.

        Stops the voice receiver and its listen loop, cancels the
        auto-disconnect timer, and disconnects the underlying voice client
        under the per-guild lock.

        Args:
            guild_id: Guild whose voice connection is being torn down.

        Returns:
            None.
        """
        async with self._voice_locks.setdefault(guild_id, asyncio.Lock()):
            # Stop voice receiver first
            receiver = self._voice_receivers.pop(guild_id, None)
            if receiver:
                receiver.stop()
            listen_task = self._voice_listen_tasks.pop(guild_id, None)
            if listen_task:
                listen_task.cancel()

            # Tear down the mixer (stops the continuous outgoing stream).
            if getattr(self, "_voice_mixers", None) is not None:
                self._voice_mixers.pop(guild_id, None)

            vc = self._voice_clients.pop(guild_id, None)
            if vc and vc.is_connected():
                try:
                    if vc.is_playing():
                        vc.stop()
                except Exception:
                    pass
                await vc.disconnect()
            task = self._voice_timeout_tasks.pop(guild_id, None)
            if task:
                task.cancel()
            self._voice_text_channels.pop(guild_id, None)
            self._voice_sources.pop(guild_id, None)

    async def play_in_voice_channel(self, guild_id: int, audio_path: str) -> bool:
        """Play an audio file in the connected voice channel.

        When the continuous mixer is installed for this guild, the clip is
        decoded to PCM and layered over the ambient bed (ducking it) so the
        reply can overlap the idle "thinking" loop seamlessly. Without a
        mixer the clip is played through the one-shot FFmpegPCMAudio path.

        Args:
            guild_id: Guild whose voice channel should play the clip.
            audio_path: Local path to the audio file to play.

        Returns:
            bool: True when playback started or completed.
        """
        vc = self._voice_clients.get(guild_id)
        if not vc or not vc.is_connected():
            return False

        # ── Mixer path (overlap + ducking) ──────────────────────────────
        mixer = getattr(self, "_voice_mixers", {}).get(guild_id) if getattr(self, "_voice_mixers", None) else None
        if mixer is not None:
            from .voice_mixer import decode_to_pcm

            pcm = await asyncio.to_thread(decode_to_pcm, audio_path)
            if pcm:
                speech_gain = float(self._voice_fx_cfg.get("speech_gain", 1.0))
                mixer.play_speech(pcm, gain=speech_gain)
                # Block until the speech child drains so callers serialise
                # replies while the ambient keeps playing underneath.
                wait_start = time.monotonic()
                while mixer.speech_active:
                    if time.monotonic() - wait_start > self.PLAYBACK_TIMEOUT:
                        logger.warning("Mixer speech playback timed out after %ds", self.PLAYBACK_TIMEOUT)
                        mixer.stop_speech()
                        break
                    await asyncio.sleep(0.05)
                self._reset_voice_timeout(guild_id)
                return True
            logger.warning("Mixer decode failed for %s; falling back to legacy playback", audio_path)

        # ── One-shot path (no mixer) ─────────────────────────────────────
        # Pause voice receiver while playing (echo prevention)
        receiver = self._voice_receivers.get(guild_id)
        if receiver:
            receiver.pause()

        try:
            # Wait for current playback to finish (with timeout)
            wait_start = time.monotonic()
            while vc.is_playing():
                if time.monotonic() - wait_start > self.PLAYBACK_TIMEOUT:
                    logger.warning("Timed out waiting for previous playback to finish")
                    vc.stop()
                    break
                await asyncio.sleep(0.1)

            done = asyncio.Event()
            loop = asyncio.get_running_loop()

            def _after(error):
                """Signal playback completion across threads.

                discord.py calls this from the audio sender thread, so the
                asyncio event must be set through
                ``call_soon_threadsafe`` rather than awaited directly.

                Args:
                    error: Exception that terminated playback, or ``None``.

                Returns:
                    None.
                """
                if error:
                    logger.error("Voice playback error: %s", error)
                loop.call_soon_threadsafe(done.set)

            source = discord.FFmpegPCMAudio(audio_path)
            source = discord.PCMVolumeTransformer(source, volume=1.0)
            vc.play(source, after=_after)
            try:
                await asyncio.wait_for(done.wait(), timeout=self.PLAYBACK_TIMEOUT)
            except asyncio.TimeoutError:
                logger.warning("Voice playback timed out after %ds", self.PLAYBACK_TIMEOUT)
                vc.stop()
            self._reset_voice_timeout(guild_id)
            return True
        finally:
            if receiver:
                receiver.resume()

    async def get_user_voice_channel(self, guild_id: int, user_id: str):
        """Return the voice channel the user is currently in, or None.

        Args:
            guild_id: Guild to look in.
            user_id: Discord user id.

        Returns:
            Optional[Any]: The user's voice channel, or ``None`` when they are
            not in one or the guild is unavailable.
        """
        if not self._client:
            return None
        guild = self._client.get_guild(guild_id)
        if not guild:
            return None
        member = guild.get_member(int(user_id))
        if not member or not member.voice:
            return None
        return member.voice.channel

    def _reset_voice_timeout(self, guild_id: int) -> None:
        """Reset the auto-disconnect inactivity timer.

        Cancels any pending timer for the guild and arms a fresh
        :meth:`_voice_timeout_handler` run, so recent activity postpones the
        disconnect.

        Args:
            guild_id: Guild whose timer is being reset.

        Returns:
            None.
        """
        task = self._voice_timeout_tasks.pop(guild_id, None)
        if task:
            task.cancel()
        timeout_task = self._spawn_task(
            self._voice_timeout_handler(guild_id),
            name=f"discord-voice-timeout-{guild_id}",
        )
        if timeout_task is not None:
            self._voice_timeout_tasks[guild_id] = timeout_task

    async def _voice_timeout_handler(self, guild_id: int) -> None:
        """Auto-disconnect after ``VOICE_TIMEOUT`` seconds of inactivity.

        Sleeps for the inactivity window, then leaves the voice channel and
        notifies the runner and the linked text channel. Skipped while the
        user has voice replies off (``/voice off``), which deliberately keeps
        the bot in the channel.

        Args:
            guild_id: Guild to leave on timeout.

        Returns:
            None.
        """
        try:
            await asyncio.sleep(self.VOICE_TIMEOUT)
        except asyncio.CancelledError:
            return
        text_ch_id = self._voice_text_channels.get(guild_id)
        # ``/voice off`` mutes spoken replies but deliberately keeps the bot in
        # the channel (leaving is ``/voice leave``). The inactivity timer only
        # counts the bot's OWN audio as activity, so under voice-off mode it
        # fires every VOICE_TIMEOUT seconds, yanks the bot out, and spams the
        # text channel with "Left voice channel (inactivity timeout)." Honor the
        # user's choice: skip the auto-disconnect while voice replies are off.
        # (The timer re-arms when the bot next speaks or hears a user.)
        _mode_getter = getattr(self, "_voice_mode_getter", None)
        if text_ch_id is not None and _mode_getter is not None:
            try:
                if _mode_getter(str(text_ch_id)) == "off":
                    return
            except Exception:
                pass
        await self.leave_voice_channel(guild_id)
        # Notify the runner so it can clean up voice_mode state
        if self._on_voice_disconnect and text_ch_id:
            try:
                self._on_voice_disconnect(str(text_ch_id))
            except Exception:
                pass
        if text_ch_id and self._client:
            ch = self._client.get_channel(text_ch_id)
            if ch:
                try:
                    await ch.send("Left voice channel (inactivity timeout).")
                except Exception:
                    pass

    def is_in_voice_channel(self, guild_id: int) -> bool:
        """Check if the bot is connected to a voice channel in this guild.

        Args:
            guild_id: Guild to inspect.

        Returns:
            bool: True when a live voice client is connected.
        """
        vc = self._voice_clients.get(guild_id)
        return vc is not None and vc.is_connected()

    def get_voice_channel_info(self, guild_id: int) -> Optional[Dict[str, Any]]:
        """Return voice channel awareness info for the given guild.

        Returns None if the bot is not in a voice channel.  Otherwise
        returns a dict with channel name, member list, count, and
        currently-speaking user IDs (from SSRC mapping).
        """
        vc = self._voice_clients.get(guild_id)
        if not vc or not vc.is_connected():
            return None

        channel = vc.channel
        if not channel:
            return None

        # Members currently in the voice channel (includes bot)
        members_info = []
        bot_user = self._client.user if self._client else None
        for m in channel.members:
            if bot_user and m.id == bot_user.id:
                continue  # skip the bot itself
            members_info.append(
                {
                    "user_id": m.id,
                    "display_name": m.display_name,
                    "is_bot": m.bot,
                }
            )

        # Currently speaking users (from SSRC mapping + active buffers)
        speaking_user_ids: set = set()
        receiver = self._voice_receivers.get(guild_id)
        if receiver:
            now = time.monotonic()
            with receiver._lock:
                for ssrc, last_t in receiver._last_packet_time.items():
                    # Consider "speaking" if audio received within last 2 seconds
                    if now - last_t < 2.0:
                        uid = receiver._ssrc_to_user.get(ssrc)
                        if uid:
                            speaking_user_ids.add(uid)

        # Tag speaking status on members
        for info in members_info:
            info["is_speaking"] = info["user_id"] in speaking_user_ids

        return {
            "channel_name": channel.name,
            "member_count": len(members_info),
            "members": members_info,
            "speaking_count": len(speaking_user_ids),
        }

    def get_voice_channel_context(self, guild_id: int) -> str:
        """Return a human-readable voice channel context string.

        Suitable for injection into the system/ephemeral prompt so the
        agent is always aware of voice channel state.
        """
        info = self.get_voice_channel_info(guild_id)
        if not info:
            return ""

        parts = [f"[Voice channel: #{info['channel_name']} — {info['member_count']} participant(s)]"]
        for m in info["members"]:
            status = " (speaking)" if m["is_speaking"] else ""
            parts.append(f"  - {m['display_name']}{status}")

        return "\n".join(parts)

    async def _voice_listen_loop(self, guild_id: int):
        """Periodically check for completed utterances and process them.

        Runs while the guild's voice receiver is active: sends a UDP keepalive
        so Discord does not drop the session, drains completed utterances from
        the receiver, and forwards each to :meth:`_process_voice_input` after
        the user allowlist check. User speech also resets the inactivity timer.

        Args:
            guild_id: Guild whose voice input is being listened to.

        Returns:
            None.
        """
        receiver = self._voice_receivers.get(guild_id)
        if not receiver:
            return
        last_keepalive = time.monotonic()
        try:
            while receiver._running:
                await asyncio.sleep(0.2)

                # Send periodic UDP keepalive to prevent Discord from
                # dropping the UDP session after ~60s of silence.
                now = time.monotonic()
                if now - last_keepalive >= self._KEEPALIVE_INTERVAL:
                    last_keepalive = now
                    try:
                        vc = self._voice_clients.get(guild_id)
                        if vc and vc.is_connected():
                            vc._connection.send_packet(b"\xf8\xff\xfe")
                    except Exception:
                        pass

                completed = receiver.check_silence()
                # Voice inputs always originate from a specific guild
                # (guild_id is in scope). Pass it so role checks are
                # guild-scoped and not cross-guild.
                _vc_guild = self._client.get_guild(guild_id) if self._client is not None else None
                for user_id, pcm_data in completed:
                    if not self._is_allowed_user(
                        str(user_id),
                        guild=_vc_guild,
                        is_dm=False,
                    ):
                        continue
                    # A user speaking to the bot is activity too — not just the
                    # bot's own playback. Reset the inactivity timer so an active
                    # listener isn't disconnected mid-conversation (this also
                    # covers voice-on text-only sessions that never play audio).
                    self._reset_voice_timeout(guild_id)
                    await self._process_voice_input(guild_id, user_id, pcm_data)
        except asyncio.CancelledError:
            pass
        except Exception as e:
            logger.error("Voice listen loop error: %s", e, exc_info=True)

    async def _process_voice_input(self, guild_id: int, user_id: int, pcm_data: bytes):
        """Convert PCM -> WAV -> STT -> callback.

        Writes the decoded PCM to a temp WAV, runs the transcription step, and
        forwards a non-empty transcript to the voice-input callback with the
        originating guild and user. The temp file is always removed.

        Args:
            guild_id: Guild the utterance came from.
            user_id: Discord user id that spoke.
            pcm_data: Raw 48 kHz stereo PCM from the receiver.

        Returns:
            None.
        """
        is_whisper_hallucination = lambda x: False

        tmp_f = temp_file(suffix=".wav", prefix="vc_listen_")
        wav_path = tmp_f.name
        tmp_f.close()
        try:
            await asyncio.to_thread(VoiceReceiver.pcm_to_wav, pcm_data, wav_path)

            def transcribe_audio(*a, **kw):
                """No-op stand-in for the external transcription call.

                Returning an unsuccessful result means a voice message never
                yields a transcript, so the check immediately below fails and
                the block exits without forwarding anything to the callback.
                """
                return {"success": False, "transcript": ""}

            result = await asyncio.to_thread(transcribe_audio, wav_path)

            if not result.get("success"):
                return
            transcript = result.get("transcript", "").strip()
            if not transcript or is_whisper_hallucination(transcript):
                return

            logger.info("Voice input from user %d: %s", user_id, transcript[:100])

            if self._voice_input_callback:
                await self._voice_input_callback(
                    guild_id=guild_id,
                    user_id=user_id,
                    transcript=transcript,
                )
        except Exception as e:
            logger.warning("Voice input processing failed: %s", e, exc_info=True)
        finally:
            try:
                remove(wav_path)
            except OSError:
                pass
