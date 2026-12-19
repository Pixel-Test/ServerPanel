// Sammelt aus allen JS-Dateien die zusammengesetzten Texte als Vorlagen ('a ' + x + ' b' -> "a {} b"), mit allen Zweigen von ?: und ||
let acorn; try { acorn = require('acorn'); } catch (e) { console.error('acorn fehlt: npm install acorn'); process.exit(2); }
const fs = require('fs'), path = require('path');
const dir = process.argv[2];
const out = [];
const MAXV = 12;
function variants(n) {                       // -> Liste möglicher Texte (Strings) für diesen Ausdruck; null = nur unbekannter Wert
  if (!n) return ['{}'];
  switch (n.type) {
    case 'Literal': return typeof n.value === 'string' ? [n.value] : ['{}'];
    case 'TemplateLiteral': {
      let res = [''];
      n.quasis.forEach((q, i) => {
        res = res.map(r => r + q.value.cooked);
        if (i < n.expressions.length) { const v = variants(n.expressions[i]); res = cart(res, v); }
      });
      return res;
    }
    case 'BinaryExpression': if (n.operator === '+') return cart(variants(n.left), variants(n.right)); return ['{}'];
    case 'ConditionalExpression': return uniq([...variants(n.consequent), ...variants(n.alternate)]);
    case 'LogicalExpression': return uniq([...variants(n.left), ...variants(n.right)]);
    case 'ParenthesizedExpression': return variants(n.expression);
    default: return ['{}'];
  }
}
const uniq = a => [...new Set(a)];
const cart = (a, b) => { const r = []; for (const x of a) for (const y of b) { r.push(x + y); if (r.length >= MAXV) return uniq(r); } return uniq(r); };
function walk(n, parentPlus, file, src) {
  if (!n || typeof n.type !== 'string') return;
  const isPlus = n.type === 'BinaryExpression' && n.operator === '+';
  if (isPlus && !parentPlus) {
    const vs = variants(n);
    for (const v of vs) if (/[A-Za-zÄÖÜäöüß]{3}/.test(v.replace(/\{\}/g, '')) && v !== '{}') out.push({ file, line: src.slice(0, n.start).split('\n').length, t: v.replace(/(\{\})+/g, '{}') });
  } else if (n.type === 'TemplateLiteral' && n.expressions.length) {
    for (const v of variants(n)) out.push({ file, line: src.slice(0, n.start).split('\n').length, t: v.replace(/(\{\})+/g, '{}') });
  }
  for (const k in n) {
    if (k === 'type' || k === 'start' || k === 'end') continue;
    const c = n[k];
    if (Array.isArray(c)) c.forEach(x => x && x.type && walk(x, isPlus && n.type === 'BinaryExpression', file, src));
    else if (c && typeof c.type === 'string') walk(c, isPlus, file, src);
  }
}
for (const f of fs.readdirSync(dir).filter(x => x.endsWith('.js'))) {
  const src = fs.readFileSync(path.join(dir, f), 'utf8');
  try { walk(acorn.parse(src, { ecmaVersion: 'latest', allowReturnOutsideFunction: true, allowAwaitOutsideFunction: true }), false, f, src); } catch (e) { console.error('PARSE', f, e.message); }
}
console.log(JSON.stringify(out));
