/** Work out "width / 2 - 4" using the script's dimensions. NaN when it isn't a sum. */
export function evaluate(text, names) {
  const t = String(text).match(/\d+\.?\d*(?:e[+-]?\d+)?|\.\d+|[A-Za-z_]\w*|[-+*/()]|\S/g) || [];
  let i = 0;
  const atom = () => {
    const x = t[i++];
    if (x === "-") return -atom();
    if (x === "+") return atom();
    if (x === "(") { const v = sum(); return t[i++] === ")" ? v : NaN; }
    if (/^[\d.]/.test(x || "")) return parseFloat(x);
    return names[x] ?? NaN;
  };
  const prod = () => { let v = atom(); while (t[i] === "*" || t[i] === "/") v = t[i++] === "*" ? v * atom() : v / atom(); return v; };
  const sum = () => { let v = prod(); while (t[i] === "+" || t[i] === "-") v = t[i++] === "+" ? v + prod() : v - prod(); return v; };
  const v = t.length ? sum() : NaN;
  return i === t.length ? v : NaN;
}
