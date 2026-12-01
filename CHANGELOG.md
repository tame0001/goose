# Changelog

All notable changes to **Goose** will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.1.0] - 2026-12-01

### Added
- **Backend (`backend/`):** FastAPI REST API server (`/api/v1/stocks`), SQLModel ORM tables, SQLite WAL database, and Yahoo Finance incremental/batch sync pipeline.
- **Shared (`shared/`):** Shared Pydantic request/response schemas and enums (`goose-shared`).
- **Web (`web/`):** Angular application with Angular Material (Material 3), SCSS styling, and the `/stock/new` stock creation page.
- **Tooling & Workflow:** Unified `uv` workspace, Ruff + Pyright checks, Prettier + Angular ESLint + TypeScript checks, `Makefile` commands, `AGENTS.md`, and single-version sync (`VERSION` + `make version V=x.y.z`).
