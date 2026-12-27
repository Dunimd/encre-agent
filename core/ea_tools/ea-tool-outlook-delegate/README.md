# Outlook Delegate

Reads, searches, and manages Outlook email and calendar via Microsoft Graph — including delegate access to another user's mailbox.

## What it does

An Outlook/M365 skill with **delegate support**: you can access another user's Outlook mailbox and calendar as their delegate. There are three sending modes — **as yourself**, **as the owner**, and **on behalf of the owner**. All three use the same Graph call (`/users/{delegate}/sendMail`) with the `from` field set; the difference between "Send As" and "Send on Behalf Of" is determined entirely by which Exchange permission the owner granted, not by the API endpoint.

## How to use

Trigger it to read, search, or manage Outlook mail and calendar, including on behalf of another user. Configure the delegate in `~/.outlook-mcp/config.json`; the delegate has their own M365 account and the owner grants them delegate access.

## Configuration

Config file: `~/.outlook-mcp/config.json`. Setup requires an Entra ID app registration, the Graph API permissions, and a client secret.

## Requirements

Bundled with Encre Agent; requires an Entra ID app registration, Graph API permissions, and the delegate/owner M365 accounts.
