/**
 * Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
 *
 * This file is part of Encre Agent.
 * The Encre Agent project belongs to the Dunimd Team.
 *
 * Licensed under the Apache License, Version 2.0 (the "License");
 * You may not use this file except in compliance with the License.
 * You may obtain a copy of the License at
 *
 *     http://www.apache.org/licenses/LICENSE-2.0
 *
 * Unless required by applicable law or agreed to in writing, software
 * distributed under the License is distributed on an "AS IS" BASIS,
 * WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
 * See the License for the specific language governing permissions and
 * limitations under the License.
 * 
 * DISCLAIMER: Users must comply with applicable AI regulations.
 * Non-compliance may result in service termination or legal liability.
 */

/**
 * Zero-layout-cost overlay scrollbars for <webview> guest documents.
 *
 * The guest page is its own document: the host renderer's overlay scrollbar
 * (ui/scrollbar-reveal.ts) cannot reach it, so the main process injects this
 * script into every webview guest on document ready (see main.ts).  The
 * behaviour mirrors the host implementation: the injected stylesheet hides the
 * native scrollbar (width/height 0, so page content never shrinks and no
 * gutter is reserved), and this script paints a fixed-position floating thumb
 * above the nearest scrollable container — or the viewport itself — only while
 * the pointer approaches its right/bottom edge.  The thumb is draggable and
 * wheel-scrollable while visible.
 *
 * Plain vanilla JS on purpose: this runs as a guest-page script, not part of
 * the renderer bundle.
 */
(function () {
  "use strict";
  if (window.__encreGuestScrollbarReveal) return;
  window.__encreGuestScrollbarReveal = true;

  /** Pointer distance from the scrollbar edge that reveals the bar. */
  var REVEAL_DISTANCE = 28;
  /** Tolerance past the outer edge so the bar doesn't blink off. */
  var EDGE_TOLERANCE = 6;
  /** Ancestor walk depth cap. */
  var MAX_ANCESTORS = 12;
  /** Visible thickness / edge inset / track padding / minimum thumb length. */
  var THICKNESS = 4;
  var EDGE_INSET = 2;
  var TRACK_PAD = 6;
  var MIN_THUMB = 24;

  /** Sentinel host meaning "the document viewport itself". */
  var DOC = {};

  function makeBar(axis) {
    return {
      axis: axis,
      thumb: null,
      host: null,
      visible: false,
      dragging: false,
      pointerId: -1,
      dragStartPos: 0,
      dragStartScroll: 0,
      trackSize: 0,
      thumbSize: 0,
      maxScroll: 0,
    };
  }
  var bars = { v: makeBar("v"), h: makeBar("h") };
  var frame = 0;
  var lastX = -1;
  var lastY = -1;
  var lastTarget = null;

  function docScroller() {
    return document.scrollingElement || document.documentElement;
  }
  function docAllowsOverlay() {
    if (!document.documentElement) return false;
    var cs = getComputedStyle(document.documentElement);
    if (cs.getPropertyValue("scrollbar-width") === "none") return false;
    var oy = cs.getPropertyValue("overflow-y");
    if (oy === "hidden" || oy === "clip") return false;
    return true;
  }
  function docScrollTop() {
    var se = docScroller();
    return (se && se.scrollTop) || window.pageYOffset || 0;
  }
  function docScrollLeft() {
    var se = docScroller();
    return (se && se.scrollLeft) || window.pageXOffset || 0;
  }
  function docClientHeight() {
    return document.documentElement.clientHeight || window.innerHeight || 0;
  }
  function docClientWidth() {
    return document.documentElement.clientWidth || window.innerWidth || 0;
  }
  function docScrollHeight() {
    var se = docScroller();
    var dh = se ? se.scrollHeight : 0;
    var bh = document.body ? document.body.scrollHeight : 0;
    return Math.max(dh, bh, docClientHeight());
  }
  function docScrollWidth() {
    var se = docScroller();
    var dw = se ? se.scrollWidth : 0;
    var bw = document.body ? document.body.scrollWidth : 0;
    return Math.max(dw, bw, docClientWidth());
  }

  function canReveal(el, axis) {
    var cs = getComputedStyle(el);
    if (cs.getPropertyValue("scrollbar-width") === "none") return false;
    var o = cs.getPropertyValue(axis === "v" ? "overflow-y" : "overflow-x");
    return o === "auto" || o === "scroll" || o === "overlay";
  }
  function isScrollable(el, axis) {
    if (el === DOC) {
      if (!docAllowsOverlay()) return false;
      if (axis === "v") return docScrollHeight() > docClientHeight() + 1;
      return docScrollWidth() > docClientWidth() + 1;
    }
    if (axis === "v") {
      return el.scrollHeight > el.clientHeight + 1 && canReveal(el, "v");
    }
    return el.scrollWidth > el.clientWidth + 1 && canReveal(el, "h");
  }

  function hostConnected(host) {
    if (!host) return false;
    if (host === DOC) return true;
    return !!(host.isConnected !== false && document.documentElement.contains(host));
  }

  function getMetrics(host, axis) {
    if (host === DOC) {
      return axis === "v"
        ? {
            scroll: docScrollTop(),
            client: docClientHeight(),
            total: docScrollHeight(),
            rect: { left: 0, top: 0, right: window.innerWidth, bottom: window.innerHeight },
          }
        : {
            scroll: docScrollLeft(),
            client: docClientWidth(),
            total: docScrollWidth(),
            rect: { left: 0, top: 0, right: window.innerWidth, bottom: window.innerHeight },
          };
    }
    var r = host.getBoundingClientRect();
    return axis === "v"
      ? { scroll: host.scrollTop, client: host.clientHeight, total: host.scrollHeight, rect: r }
      : { scroll: host.scrollLeft, client: host.clientWidth, total: host.scrollWidth, rect: r };
  }

  function setScroll(host, axis, value) {
    if (host === DOC) {
      if (axis === "v") {
        window.scrollTo(window.pageXOffset || 0, value);
        if (docScroller()) {
          try { docScroller().scrollTop = value; } catch (e) {}
        }
      } else {
        window.scrollTo(value, window.pageYOffset || 0);
        if (docScroller()) {
          try { docScroller().scrollLeft = value; } catch (e) {}
        }
      }
      return;
    }
    if (axis === "v") host.scrollTop = value;
    else host.scrollLeft = value;
  }

  function scrollByDelta(host, axis, delta) {
    if (host === DOC) {
      if (axis === "v") window.scrollBy(0, delta);
      else window.scrollBy(delta, 0);
      return;
    }
    if (axis === "v") host.scrollTop += delta;
    else host.scrollLeft += delta;
  }

  function hideBar(bar, force) {
    if (bar.dragging && !force) return;
    if (!bar.host && !bar.visible && !bar.dragging) return;
    if (bar.dragging) {
      bar.dragging = false;
      if (bar.thumb) bar.thumb.classList.remove("dragging");
      if (bar.thumb && bar.pointerId >= 0) {
        try {
          if (bar.thumb.hasPointerCapture(bar.pointerId)) {
            bar.thumb.releasePointerCapture(bar.pointerId);
          }
        } catch (e) {}
      }
      bar.pointerId = -1;
    }
    bar.visible = false;
    if (bar.thumb) bar.thumb.classList.remove("visible");
    bar.host = null;
  }

  function layoutBar(bar) {
    var host = bar.host;
    var thumb = bar.thumb;
    if (!host || !thumb) return false;
    if (!hostConnected(host)) return false;
    if (thumb.parentNode !== (document.body || document.documentElement)) {
      (document.body || document.documentElement).appendChild(thumb);
    }

    var m = getMetrics(host, bar.axis);
    var rect = m.rect;
    if (rect.width <= 0 || rect.height <= 0) return false;
    var maxScroll = m.total - m.client;
    if (maxScroll <= 1) return false;

    var vw = window.innerWidth;
    var vh = window.innerHeight;

    if (bar.axis === "v") {
      var trackTop = Math.max(rect.top, 0) + TRACK_PAD;
      var trackBottom = Math.min(rect.bottom, vh) - TRACK_PAD;
      var trackV = trackBottom - trackTop;
      if (trackV <= 8) return false;
      var thumbH = Math.min(
        trackV,
        Math.max(MIN_THUMB, (trackV * m.client) / Math.max(1, m.total))
      );
      var ratioV = Math.min(1, Math.max(0, m.scroll / maxScroll));
      var x = Math.min(
        Math.max(rect.right - THICKNESS - EDGE_INSET, 0),
        Math.max(0, vw - THICKNESS)
      );
      var y = trackTop + ratioV * (trackV - thumbH);
      bar.trackSize = trackV;
      bar.thumbSize = thumbH;
      bar.maxScroll = maxScroll;
      thumb.style.width = THICKNESS + "px";
      thumb.style.height = thumbH + "px";
      thumb.style.transform = "translate3d(" + x + "px," + y + "px,0)";
      return true;
    }

    var trackLeft = Math.max(rect.left, 0) + TRACK_PAD;
    var trackRight = Math.min(rect.right, vw) - TRACK_PAD;
    var trackH = trackRight - trackLeft;
    if (trackH <= 8) return false;
    var thumbW = Math.min(
      trackH,
      Math.max(MIN_THUMB, (trackH * m.client) / Math.max(1, m.total))
    );
    var ratioH = Math.min(1, Math.max(0, m.scroll / maxScroll));
    var yH = Math.min(
      Math.max(rect.bottom - THICKNESS - EDGE_INSET, 0),
      Math.max(0, vh - THICKNESS)
    );
    var xH = trackLeft + ratioH * (trackH - thumbW);
    bar.trackSize = trackH;
    bar.thumbSize = thumbW;
    bar.maxScroll = maxScroll;
    thumb.style.width = thumbW + "px";
    thumb.style.height = THICKNESS + "px";
    thumb.style.transform = "translate3d(" + xH + "px," + yH + "px,0)";
    return true;
  }

  function refreshBar(bar) {
    if (!bar.host) {
      hideBar(bar);
      return false;
    }
    if (!layoutBar(bar)) {
      hideBar(bar);
      return false;
    }
    if (!bar.visible) {
      bar.visible = true;
      if (bar.thumb) bar.thumb.classList.add("visible");
    }
    return true;
  }

  function showBar(bar, host) {
    bar.host = host;
    refreshBar(bar);
  }

  function findUnderPointer(start, x, y) {
    var vertical = null;
    var horizontal = null;
    var el = start;
    var depth = 0;

    while (el && depth < MAX_ANCESTORS) {
      if (el instanceof HTMLElement && el !== document.documentElement && el !== document.body) {
        var rect = el.getBoundingClientRect();
        if (rect.width > 0 && rect.height > 0) {
          var insideY = y >= rect.top && y <= rect.bottom;
          var insideX = x >= rect.left && x <= rect.right;
          var nearRight =
            insideY &&
            x >= rect.right - REVEAL_DISTANCE &&
            x <= rect.right + EDGE_TOLERANCE;
          var nearBottom =
            insideX &&
            y >= rect.bottom - REVEAL_DISTANCE &&
            y <= rect.bottom + EDGE_TOLERANCE;
          if (!vertical && nearRight && isScrollable(el, "v")) vertical = el;
          if (!horizontal && nearBottom && isScrollable(el, "h")) horizontal = el;
          if (vertical && horizontal) break;
        }
      }
      el = el.parentElement;
      depth++;
    }

    // Viewport fallback: pages whose scrolling element is <html>/<body>.
    var vw = window.innerWidth;
    var vh = window.innerHeight;
    if (!vertical && x >= vw - REVEAL_DISTANCE && x <= vw + EDGE_TOLERANCE) {
      if (isScrollable(DOC, "v")) vertical = DOC;
    }
    if (!horizontal && y >= vh - REVEAL_DISTANCE && y <= vh + EDGE_TOLERANCE) {
      if (isScrollable(DOC, "h")) horizontal = DOC;
    }
    return { v: vertical, h: horizontal };
  }

  function update(x, y, start) {
    if (bars.v.dragging || bars.h.dragging) {
      if (bars.v.host) refreshBar(bars.v);
      if (bars.h.host) refreshBar(bars.h);
      return;
    }

    var thumbTarget = start && start.closest ? start.closest(".encre-guest-scrollbar-thumb") : null;
    if (thumbTarget) {
      var axis = thumbTarget.classList.contains("encre-guest-scrollbar-thumb--h") ? "h" : "v";
      var bar = bars[axis];
      var other = axis === "v" ? bars.h : bars.v;
      if (bar.host && hostConnected(bar.host)) {
        refreshBar(bar);
        hideBar(other);
        return;
      }
    }

    var found = findUnderPointer(start, x, y);
    if (found.v) showBar(bars.v, found.v);
    else hideBar(bars.v);
    if (found.h) showBar(bars.h, found.h);
    else hideBar(bars.h);
  }

  function onThumbPointerDown(bar, ev) {
    if (ev.button !== 0 || !bar.host || !bar.thumb) return;
    ev.preventDefault();
    ev.stopPropagation();
    bar.dragging = true;
    bar.pointerId = ev.pointerId;
    lastX = ev.clientX;
    lastY = ev.clientY;
    bar.dragStartPos = bar.axis === "v" ? ev.clientY : ev.clientX;
    bar.dragStartScroll = getMetrics(bar.host, bar.axis).scroll;
    bar.visible = true;
    bar.thumb.classList.add("visible");
    bar.thumb.classList.add("dragging");
    try { bar.thumb.setPointerCapture(ev.pointerId); } catch (e) {}
  }

  function onThumbPointerMove(bar, ev) {
    if (!bar.dragging || ev.pointerId !== bar.pointerId || !bar.host) return;
    ev.preventDefault();
    lastX = ev.clientX;
    lastY = ev.clientY;
    var travel = bar.trackSize - bar.thumbSize;
    if (travel <= 0) return;
    var pos = bar.axis === "v" ? ev.clientY : ev.clientX;
    var delta = pos - bar.dragStartPos;
    var next = bar.dragStartScroll + (delta / travel) * bar.maxScroll;
    setScroll(bar.host, bar.axis, next);
    layoutBar(bar);
  }

  function finishDrag(bar, ev) {
    if (!bar.dragging) return;
    if (ev) {
      lastX = ev.clientX;
      lastY = ev.clientY;
    }
    bar.dragging = false;
    bar.pointerId = -1;
    if (bar.thumb) {
      bar.thumb.classList.remove("dragging");
      if (ev) {
        try {
          if (bar.thumb.hasPointerCapture(ev.pointerId)) {
            bar.thumb.releasePointerCapture(ev.pointerId);
          }
        } catch (e) {}
      }
    }
    if (lastX < 0 || lastY < 0) {
      hideBar(bar, true);
      return;
    }
    var under = document.elementFromPoint(lastX, lastY);
    update(lastX, lastY, under instanceof Element ? under : null);
  }

  function onThumbWheel(bar, ev) {
    if (!bar.host) return;
    ev.preventDefault();
    if (bar.axis === "v") {
      scrollByDelta(bar.host, "v", ev.deltaY);
    } else {
      scrollByDelta(bar.host, "h", ev.deltaX || ev.deltaY);
    }
    refreshBar(bar);
  }

  function createThumb(axis) {
    var bar = bars[axis];
    var thumb = document.createElement("div");
    thumb.className = "encre-guest-scrollbar-thumb encre-guest-scrollbar-thumb--" + axis;
    thumb.setAttribute("aria-hidden", "true");
    thumb.addEventListener("pointerdown", function (ev) { onThumbPointerDown(bar, ev); });
    thumb.addEventListener("pointermove", function (ev) { onThumbPointerMove(bar, ev); });
    thumb.addEventListener("pointerup", function (ev) { finishDrag(bar, ev); });
    thumb.addEventListener("pointercancel", function (ev) { finishDrag(bar, ev); });
    thumb.addEventListener("lostpointercapture", function (ev) { finishDrag(bar, ev); });
    thumb.addEventListener("wheel", function (ev) { onThumbWheel(bar, ev); }, { passive: false });
    (document.body || document.documentElement).appendChild(thumb);
    return thumb;
  }

  bars.v.thumb = createThumb("v");
  bars.h.thumb = createThumb("h");

  window.addEventListener(
    "mousemove",
    function (ev) {
      lastX = ev.clientX;
      lastY = ev.clientY;
      lastTarget = ev.target instanceof Element ? ev.target : null;
      if (frame) return;
      frame = window.requestAnimationFrame(function () {
        frame = 0;
        update(lastX, lastY, lastTarget);
      });
    },
    { passive: true }
  );

  function onAnyScroll(ev) {
    var target = ev.target;
    if (bars.v.host) {
      if (bars.v.host === DOC ? (target === document || target === docScroller()) : target === bars.v.host) {
        refreshBar(bars.v);
      }
    }
    if (bars.h.host) {
      if (bars.h.host === DOC ? (target === document || target === docScroller()) : target === bars.h.host) {
        refreshBar(bars.h);
      }
    }
  }
  document.addEventListener("scroll", onAnyScroll, true);
  window.addEventListener("scroll", function () {
    if (bars.v.host === DOC) refreshBar(bars.v);
    if (bars.h.host === DOC) refreshBar(bars.h);
  });

  window.addEventListener("resize", function () {
    if (bars.v.host) refreshBar(bars.v);
    if (bars.h.host) refreshBar(bars.h);
  });

  function clear() {
    if (frame) {
      window.cancelAnimationFrame(frame);
      frame = 0;
    }
    hideBar(bars.v, true);
    hideBar(bars.h, true);
  }
  document.documentElement.addEventListener("mouseleave", clear);
  window.addEventListener("blur", clear);
  window.addEventListener("mouseout", function (ev) {
    if (!ev.relatedTarget) clear();
  });
})();