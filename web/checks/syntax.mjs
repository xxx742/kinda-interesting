import { readFileSync, readdirSync } from 'node:fs';
import { join } from 'node:path';
import { SourceMap } from 'node:module';
import { transformSync } from 'esbuild';
import { parseAst } from 'rollup/parseAst';

export function filesUnder(dir, extension) {
  return readdirSync(dir, { withFileTypes: true })
    .flatMap(entry => entry.isDirectory() ? filesUnder(join(dir, entry.name), extension) :
      extension.test(entry.name) ? [join(dir, entry.name)] : []);
}

export function parseSource(raw, loader = 'jsx') {
  const { code, map } = transformSync(raw, {
    loader,
    jsxFactory: '__ui', jsxFragment: '__fragment',
    sourcemap: 'external', legalComments: 'none',
  });
  const sourceMap = new SourceMap(JSON.parse(map));
  return {
    code,
    tree: parseAst(code),
    line(offset) {
      const prefix = code.slice(0, offset).split('\n');
      return sourceMap.findEntry(prefix.length - 1, prefix.at(-1).length).originalLine + 1;
    },
  };
}

export function parseFile(file, source = false) {
  const raw = readFileSync(file, 'utf8');
  if (source) return parseSource(raw, file.endsWith('.jsx') ? 'jsx' : 'js');
  return { code: raw, tree: parseAst(raw), line: offset => raw.slice(0, offset).split('\n').length };
}

export function walk(node, visit, parents = []) {
  if (!node?.type) return;
  if (visit(node, parents) === false) return;
  const path = [node, ...parents];
  for (const child of Object.values(node)) {
    if (Array.isArray(child)) {
      for (const item of child) walk(item, visit, path);
    } else {
      walk(child, visit, path);
    }
  }
}

export function literal(node) {
  if (node.type === 'Literal' && typeof node.value === 'string') return node.value;
  if (node.type === 'TemplateElement') return node.value.cooked;
}
