# 001. Record architecture decisions

Date: 2026-07-08
Status: accepted

## Context

This template makes structural choices (src/ layout, layer rules, strict typing, tooling) that
later work builds on. Without a written record, such decisions get re-litigated or silently
reversed, and newcomers cannot tell deliberate choices from accidents.

## Decision

We record decisions that would be expensive to reverse as Architecture Decision Records in
`docs/adr/`, numbered sequentially as `NNN-short-title.md`, each with Context, Decision, and
Consequences sections.

## Consequences

Every hard-to-reverse choice has a discoverable rationale. Prior ADRs are binding; superseding
one requires a new ADR that references it. Small day-to-day choices stay out of the log.
