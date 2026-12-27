# Upstash Redis KV

Reads and writes Redis-compatible key-value data on Upstash over its REST API.

## What it does

A thin client for Upstash's Redis-compatible KV store, accessed over REST. It supports string `get`/`set`, multiple keys in one call, counters, lists, sets, hashes, and sorted sets — covering the common key-value and collection patterns without a persistent connection.

## How to use

Trigger it when the user wants to read or write data in Upstash Redis. The credentials come from `UPSTASH_REDIS_REST_URL` and `UPSTASH_REDIS_REST_TOKEN` environment variables by default, with `--url` / `--token` overrides available.

## Configuration

Required environment variables: `UPSTASH_REDIS_REST_URL`, `UPSTASH_REDIS_REST_TOKEN` (or pass `--url` / `--token`).

## Requirements

Bundled with Encre Agent; requires an Upstash Redis database with REST credentials.
