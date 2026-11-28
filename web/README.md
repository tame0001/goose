# Goose Web (`web/`)

Angular web application for Goose, built with Standalone Components, Signals, Angular Material (Material 3), and SCSS.

---

## Folder Structure

```text
web/
├── src/
│   ├── app/
│   │   ├── core/
│   │   │   ├── models/       # TypeScript interfaces mirroring shared/ schemas
│   │   │   └── services/     # HTTP services communicating with backend API
│   │   ├── features/         # Feature pages and domain components
│   │   ├── app.config.ts     # Application providers (Router, HttpClient, SSR hydration)
│   │   └── app.routes.ts     # Route definitions
│   ├── material-theme.scss   # Angular Material 3 theme configuration
│   ├── _mixins.scss          # Responsive breakpoint mixins (mobile, tablet, desktop)
│   └── styles.scss           # Global styles and lightweight layout utilities
├── angular.json              # Angular CLI & SCSS schematic configuration
├── eslint.config.js          # Angular ESLint + Prettier flat config
├── .prettierrc               # Prettier formatting rules
├── AGENTS.md                 # Angular coding standards
└── package.json              # Dependencies and npm scripts
```

---

## Development & Build

Install dependencies:

```bash
npm --prefix web install
```

Run dev server, production build, or unit tests (Vitest):

```bash
make web                      # Start dev server → http://localhost:4200
npm --prefix web run build    # Production + SSR build
npm --prefix web test         # Run unit tests with Vitest
```

---

## Linting, Formatting & Typechecking

Run from the repository root:

```bash
make check-web                # Runs prettier --check, ng lint, and tsc --noEmit
make format-web               # Auto-formats src/**/*.{ts,html,scss} with Prettier
```

---

## Guidelines

* Angular best practices: [`AGENTS.md`](AGENTS.md)
