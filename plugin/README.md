# opencode-live — GUI plugin

This folder is the OpenCode Desktop GUI plugin. It is loaded from the global
`opencode.jsonc` and exports `./gui-experimental`.

See the [root README](../README.md) for setup, options and troubleshooting.

```bash
npm install
npm run build   # -> dist/gui-experimental.cjs
```

`dist/` is committed on purpose: OpenCode loads the built bundle directly and
does not run a bundler.
