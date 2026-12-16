// One-time migration renderer. Usage:
//   node render.mjs <pantheon_backend root> <output dir>
//
// For every app it bundles the app's own Privacy.tsx / TermsOfUse.tsx with esbuild and renders
// them to static HTML with react-dom/server. Two renders per page:
//   old      the page exactly as the app renders it today (the app's own LegalPage component)
//   fragment the same page through tools/migrate/shim/LegalPage.tsx (semantic HTML, no inline
//            styles); null for apps whose pages do not use a LegalPage component (iaso)
// Output: <output dir>/<app>/<doc>.json  with { old, fragment, capture }.
import { build } from 'esbuild'
import { createRequire } from 'node:module'
import { mkdirSync, writeFileSync } from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const HERE = path.dirname(fileURLToPath(import.meta.url))
const require = createRequire(import.meta.url)
const SHIM = path.join(HERE, 'shim', 'LegalPage.tsx')
const BUILD_DIR = path.join(HERE, '.build')

const [, , ROOT, OUT] = process.argv
if (!ROOT || !OUT) {
  console.error('usage: node render.mjs <pantheon_backend root> <output dir>')
  process.exit(2)
}

// dir: where the app keeps its sources; shim: whether its pages use components/LegalPage;
// realLegal: file the shim imports CONTACT (and LEGAL_UPDATED) from.
const APPS = {
  atlume: { dir: 'web', shim: true, eyebrow: 'Atlume legal', glance: true, realLegal: 'src/config.ts' },
  backtalk: { dir: 'web', shim: true, eyebrow: 'Backtalk legal', glance: false, realLegal: 'src/components/LegalPage.tsx' },
  greekverse: { dir: 'web', shim: true, eyebrow: 'Greekverse legal', glance: false, realLegal: 'src/components/LegalPage.tsx' },
  iaso: { dir: 'ui', shim: false },
  oops: { dir: 'web', shim: true, eyebrow: 'Oops legal', glance: false, realLegal: 'src/components/LegalPage.tsx' },
  rondo: { dir: 'web', shim: true, eyebrow: 'Rondo legal', glance: false, realLegal: 'src/components/LegalPage.tsx' },
}
const DOCS = { privacy: 'Privacy', terms: 'TermsOfUse' }

// Make every app import ONE copy of react / react-dom / react-router from tools/migrate/node_modules,
// even when the app has its own node_modules (two copies of React break rendering).
const singleCopy = {
  name: 'single-copy',
  setup(b) {
    b.onResolve({ filter: /^(react|react-dom|react-router|react-router-dom)(\/.*)?$/ }, async (args) => {
      if (args.pluginData && args.pluginData.skip) return undefined
      const r = await b.resolve(args.path, { resolveDir: HERE, kind: args.kind, pluginData: { skip: true } })
      if (r.errors.length > 0) return { errors: r.errors }
      return { path: r.path }
    })
  },
}

function shimPlugin(realLegalFile) {
  return {
    name: 'legal-shim',
    setup(b) {
      b.onResolve({ filter: /(^|\/)components\/LegalPage$/ }, () => ({ path: SHIM }))
      b.onResolve({ filter: /^@real-legal$/ }, () => ({ path: realLegalFile }))
    },
  }
}

async function renderPage({ pagesDir, file, plugins, tag }) {
  const contents = [
    "import { createElement } from 'react'",
    "import { renderToStaticMarkup } from 'react-dom/server'",
    "import { MemoryRouter } from 'react-router-dom'",
    `import Page from './${file}'`,
    'export function render() {',
    '  return renderToStaticMarkup(createElement(MemoryRouter, null, createElement(Page)))',
    '}',
    'export function capture() { return globalThis.__capture || null }',
  ].join('\n')

  const result = await build({
    stdin: { contents, resolveDir: pagesDir, sourcefile: `entry-${tag}.ts`, loader: 'ts' },
    bundle: true,
    write: false,
    platform: 'node',
    format: 'cjs',
    jsx: 'automatic',
    tsconfigRaw: '{"compilerOptions":{"jsx":"react-jsx"}}',
    define: { 'process.env.NODE_ENV': '"production"' },
    logLevel: 'error',
    plugins,
  })

  mkdirSync(BUILD_DIR, { recursive: true })
  const bundlePath = path.join(BUILD_DIR, `${tag}.cjs`)
  writeFileSync(bundlePath, result.outputFiles[0].text)
  globalThis.__capture = null
  const mod = require(bundlePath)
  const html = mod.render()
  return { html, capture: mod.capture() }
}

let failures = 0
for (const [app, cfg] of Object.entries(APPS)) {
  const appRoot = path.join(ROOT, app, cfg.dir)
  const pagesDir = path.join(appRoot, 'src', 'pages')
  for (const [doc, file] of Object.entries(DOCS)) {
    try {
      const old = await renderPage({ pagesDir, file, plugins: [singleCopy], tag: `${app}-${doc}-old` })
      let fragment = null
      let capture = null
      if (cfg.shim) {
        globalThis.__LEGAL_OPTS = { eyebrow: cfg.eyebrow, glance: cfg.glance }
        const realFile = path.join(appRoot, cfg.realLegal)
        const shimmed = await renderPage({
          pagesDir,
          file,
          plugins: [shimPlugin(realFile), singleCopy],
          tag: `${app}-${doc}-shim`,
        })
        fragment = shimmed.html
        capture = shimmed.capture
      }
      const dir = path.join(OUT, app)
      mkdirSync(dir, { recursive: true })
      writeFileSync(path.join(dir, `${doc}.json`), JSON.stringify({ old: old.html, fragment, capture }, null, 1))
      console.log(`rendered ${app}/${doc}`)
    } catch (err) {
      failures += 1
      console.error(`FAILED ${app}/${doc}: ${err && err.stack ? err.stack : err}`)
    }
  }
}
process.exit(failures === 0 ? 0 : 1)
