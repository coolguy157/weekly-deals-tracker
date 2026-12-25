/**
 * Zero-dependency TypeScript architecture guardrails (mirrors Python's test_architecture_guardrails.py).
 * Uses the already-installed `typescript` compiler API (no extra npm packages).
 */

import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import ts from 'typescript';
import { describe, expect, it } from 'vitest';

const WEB_SRC = path.dirname(fileURLToPath(import.meta.url));

function walkTsFiles(dir: string): string[] {
  const results: string[] = [];
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) {
      results.push(...walkTsFiles(full));
    } else if (entry.name.endsWith('.ts') && !entry.name.endsWith('.test.ts')) {
      results.push(full);
    }
  }
  return results;
}

function relFromWebSrc(filePath: string): string {
  return path.relative(WEB_SRC, filePath).replace(/\\/g, '/');
}

function computeCyclomaticComplexity(fnNode: ts.Node): number {
  let complexity = 1;
  function visit(node: ts.Node): void {
    // Do not count branches inside nested functions.
    if (
      node !== fnNode &&
      (ts.isFunctionDeclaration(node) ||
        ts.isFunctionExpression(node) ||
        ts.isArrowFunction(node) ||
        ts.isMethodDeclaration(node))
    ) {
      return;
    }
    if (
      ts.isIfStatement(node) ||
      ts.isForStatement(node) ||
      ts.isForInStatement(node) ||
      ts.isForOfStatement(node) ||
      ts.isWhileStatement(node) ||
      ts.isDoStatement(node) ||
      ts.isConditionalExpression(node) ||
      ts.isCatchClause(node) ||
      (ts.isCaseClause(node) && node.statements.length > 0)
    ) {
      complexity++;
    } else if (
      ts.isBinaryExpression(node) &&
      (node.operatorToken.kind === ts.SyntaxKind.AmpersandAmpersandToken ||
        node.operatorToken.kind === ts.SyntaxKind.BarBarToken ||
        node.operatorToken.kind === ts.SyntaxKind.QuestionQuestionToken)
    ) {
      complexity++;
    }
    ts.forEachChild(node, visit);
  }
  ts.forEachChild(fnNode, visit);
  return complexity;
}

function getFunctionName(node: ts.Node): string {
  if (ts.isFunctionDeclaration(node) && node.name) return node.name.text;
  if (ts.isMethodDeclaration(node) && ts.isIdentifier(node.name)) return node.name.text;
  if (ts.isVariableDeclaration(node.parent) && ts.isIdentifier(node.parent.name)) {
    return node.parent.name.text;
  }
  return '<anonymous>';
}

describe('web architecture guardrails', () => {
  const files = walkTsFiles(WEB_SRC);

  it('forbids inline onclick/onchange strings and window.__ globals', () => {
    const offenders: string[] = [];
    for (const file of files) {
      const content = fs.readFileSync(file, 'utf8');
      const rel = relFromWebSrc(file);
      if (/\bon(?:click|change)=["']/.test(content)) {
        offenders.push(`${rel}: inline onclick=/onchange= attribute`);
      }
      if (/window\.__\w+/.test(content)) {
        offenders.push(`${rel}: window.__ global binding`);
      }
    }
    expect(offenders).toEqual([]);
  });

  it('keeps data-* action contracts aligned between renderers and controllers', () => {
    const renderer = fs.readFileSync(path.join(WEB_SRC, 'lib/renderer.ts'), 'utf8');
    const categorize = fs.readFileSync(path.join(WEB_SRC, 'lib/categorize.ts'), 'utf8');
    const shoppingList = fs.readFileSync(path.join(WEB_SRC, 'lib/shopping_list.ts'), 'utf8');
    const feedCtrl = fs.readFileSync(path.join(WEB_SRC, 'views/feed_controller.ts'), 'utf8');
    const catCtrl = fs.readFileSync(path.join(WEB_SRC, 'views/categorize_controller.ts'), 'utf8');
    const drawerCtrl = fs.readFileSync(path.join(WEB_SRC, 'views/drawer_controller.ts'), 'utf8');

    expect(renderer).toContain('data-toggle-group=');
    expect(renderer).toContain('data-toggle-group-all=');
    expect(renderer).toContain('data-toggle-single-rate=');
    expect(renderer).toContain('data-toggle-shopping-item=');
    expect(renderer).toContain('data-rate-deal-id=');
    expect(categorize).toContain('data-rate-deal-id=');
    expect(shoppingList).toContain('data-list-toggle-index=');
    expect(shoppingList).toContain('data-list-remove-index=');

    expect(feedCtrl).toContain('data-toggle-group');
    expect(feedCtrl).toContain('data-toggle-group-all');
    expect(feedCtrl).toContain('data-toggle-single-rate');
    expect(feedCtrl).toContain('data-toggle-shopping-item');
    expect(feedCtrl).toContain('data-rate-deal-id');
    expect(catCtrl).toContain('data-rate-deal-id');
    expect(drawerCtrl).toContain('data-list-toggle-index');
    expect(drawerCtrl).toContain('data-list-remove-index');
  });

  it('enforces pure web/src/lib layering (no imports from views, state, or main)', () => {
    const offenders: string[] = [];
    for (const file of files) {
      const rel = relFromWebSrc(file);
      if (!rel.startsWith('lib/')) continue;
      const content = fs.readFileSync(file, 'utf8');
      const sf = ts.createSourceFile(rel, content, ts.ScriptTarget.ES2022, true);
      sf.forEachChild((node) => {
        if (ts.isImportDeclaration(node) && ts.isStringLiteral(node.moduleSpecifier)) {
          const spec = node.moduleSpecifier.text;
          if (/\/(views|state)\/|\/main$/.test(spec)) {
            offenders.push(`${rel} imports ${spec}`);
          }
        }
      });
    }
    expect(offenders).toEqual([]);
  });

  it('restricts localStorage access to lib/preferences.ts', () => {
    const offenders: string[] = [];
    for (const file of files) {
      const rel = relFromWebSrc(file);
      if (rel === 'lib/preferences.ts') continue;
      const content = fs.readFileSync(file, 'utf8');
      if (/\blocalStorage\b/.test(content)) {
        offenders.push(rel);
      }
    }
    expect(offenders).toEqual([]);
  });

  it('forbids hardcoded history-callout thresholds in lib/formatters.ts', () => {
    const content = fs.readFileSync(path.join(WEB_SRC, 'lib/formatters.ts'), 'utf8');
    expect(content).toContain('GENERATED_HISTORY_SUMMARY_POLICY');
    expect(content).not.toMatch(/avg\s*\*\s*1\.05/);
    expect(content).not.toMatch(/pctAboveMin\s*>=\s*25/);
    expect(content).not.toMatch(/pctAboveMin\s*>=\s*20/);
  });

  it('enforces per-function cyclomatic complexity budget across web/src', () => {
    const defaultMax = 18;
    // Ratchet-only caps for pre-existing complex template/render functions.
    const grandfatheredCaps: Record<string, number> = {
      'lib/badges.ts:renderBadgeHtml': 40,
      'lib/renderer.ts:renderMultiItemGroupCard': 105,
      'lib/renderer.ts:renderSingleItemCard': 42,
      'lib/renderer.ts:renderGroupedTableView': 90,
      'lib/renderer.ts:renderFlatTableView': 24,
      'lib/renderer.ts:<anonymous>': 68,
      'lib/grouping.ts:buildGroupObject': 65,
      'lib/scoring.ts:filterAndSortGroups': 45,
      'lib/scoring.ts:filterAndSortDealsFlat': 35,
      'lib/categorize.ts:renderCategorizeItemsHTML': 24,
      'lib/categorize.ts:<anonymous>': 24,
      'lib/formatters.ts:getPointsExtrapolatedInfo': 28,
      'views/feed_controller.ts:renderDeals': 24,
    };

    const offenders: string[] = [];
    for (const file of files) {
      const rel = relFromWebSrc(file);
      if (rel.startsWith('generated/')) continue;
      const content = fs.readFileSync(file, 'utf8');
      const sf = ts.createSourceFile(rel, content, ts.ScriptTarget.ES2022, true);

      function walk(node: ts.Node): void {
        if (
          ts.isFunctionDeclaration(node) ||
          ts.isFunctionExpression(node) ||
          ts.isArrowFunction(node) ||
          ts.isMethodDeclaration(node)
        ) {
          const score = computeCyclomaticComplexity(node);
          const name = getFunctionName(node);
          const key = `${rel}:${name}`;
          const cap = grandfatheredCaps[key] ?? defaultMax;
          if (score > cap) {
            offenders.push(`${key}: complexity ${score} (cap ${cap})`);
          }
        }
        ts.forEachChild(node, walk);
      }
      walk(sf);
    }
    expect(offenders).toEqual([]);
  });
});
