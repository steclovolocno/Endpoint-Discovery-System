#!/usr/bin/env node
'use strict';

/**
 * Точка входа Node.js JS-анализатора.
 *
 * Принимает JS-код через stdin, возвращает JSON со списком сетевых вызовов,
 * включая результаты ConditionalExpression / LogicalExpression (несколько
 * URL для одного call site), вызовы axios.create / ky.create / got.extend
 * инстансов с baseURL, new URL(...), new WebSocket(...) и new EventSource(...).
 */

const acorn = require('acorn');
const walkLib = require('acorn-walk');

const {
  buildScopes,
  findScopeForAncestors,
} = require('./ast_utils');
const { tryExtractFetch } = require('./extractors/fetch');
const { detectXhrInstances, tryExtractXhrOpen } = require('./extractors/xhr');
const { tryExtractAxios } = require('./extractors/axios');
const { tryExtractJQuery } = require('./extractors/jquery');
const { tryExtractInstanceCall } = require('./extractors/instance');
const { tryExtractWebSocketLike } = require('./extractors/websocket');


function readStdin() {
  return new Promise((resolve, reject) => {
    let data = '';
    process.stdin.setEncoding('utf8');
    process.stdin.on('data', (chunk) => { data += chunk; });
    process.stdin.on('end', () => resolve(data));
    process.stdin.on('error', reject);
  });
}

function parseJs(code) {
  const opts = {
    ecmaVersion: 'latest',
    locations: true,
    allowReturnOutsideFunction: true,
    allowAwaitOutsideFunction: true,
    allowImportExportEverywhere: true,
  };
  try {
    return acorn.parse(code, Object.assign({ sourceType: 'module' }, opts));
  } catch (_e) {
    try {
      return acorn.parse(code, Object.assign({ sourceType: 'script' }, opts));
    } catch (_e2) {
      return null;
    }
  }
}

function postProcessItem(item) {
  if (!item) return null;
  if (item.url) {
    const idx = item.url.indexOf('?');
    if (idx >= 0) {
      const q = item.url.slice(idx + 1);
      const set = new Set(item.query_params || []);
      const re = /(^|[&;])([^=&;]+)=/g;
      let mm;
      while ((mm = re.exec(q))) {
        const key = decodeURIComponent(mm[2] || '');
        if (key) set.add(key);
      }
      item.query_params = Array.from(set).filter((k) => !!k && !k.includes('${'));
    }
  }
  return item;
}

async function main() {
  let code = '';
  try {
    code = await readStdin();
  } catch (e) {
    process.stderr.write('stdin_read_error: ' + e.message + '\n');
    process.exit(2);
  }

  if (!code || !code.trim()) {
    process.stdout.write(JSON.stringify({ calls: [] }));
    return;
  }

  const ast = parseJs(code);
  if (!ast) {
    process.stdout.write(JSON.stringify({ calls: [], error: 'parse_error' }));
    return;
  }

  const { rootScope, scopeMap } = buildScopes(ast);
  const xhrVars = detectXhrInstances(ast);

  const calls = [];

  walkLib.ancestor(ast, {
    CallExpression(node, _state, ancestors) {
      const scope = findScopeForAncestors(ancestors, scopeMap, rootScope);
      const ctx = { scope };

      let items = tryExtractFetch(node, ctx);
      if (!items.length) items = tryExtractAxios(node, ctx);
      if (!items.length) items = tryExtractJQuery(node, ctx);
      if (!items.length) items = tryExtractXhrOpen(node, ctx, xhrVars);
      if (!items.length) items = tryExtractInstanceCall(node, ctx);

      for (const it of items) {
        const proc = postProcessItem(it);
        if (proc) calls.push(proc);
      }
    },

    NewExpression(node, _state, ancestors) {
      const scope = findScopeForAncestors(ancestors, scopeMap, rootScope);
      const ctx = { scope };
      const items = tryExtractWebSocketLike(node, ctx);
      for (const it of items) {
        const proc = postProcessItem(it);
        if (proc) calls.push(proc);
      }
    },
  });

  process.stdout.write(JSON.stringify({ calls }));
}

main().catch((e) => {
  process.stderr.write('analyzer_fatal: ' + (e && e.message ? e.message : String(e)) + '\n');
  process.exit(3);
});
