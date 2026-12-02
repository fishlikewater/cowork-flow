// Tokenize a four-operator arithmetic expression string.
export function tokenize(input) {
  const tokens = []
  let index = 0
  while (index < input.length) {
    const ch = input[index]
    if (ch === ' ' || ch === '\t') {
      index += 1
      continue
    }
    if (ch >= '0' && ch <= '9') {
      let end = index
      while (end < input.length && ((input[end] >= '0' && input[end] <= '9') || input[end] === '.')) {
        end += 1
      }
      tokens.push({ type: 'number', value: input.slice(index, end) })
      index = end
      continue
    }
    if ('+-*/'.includes(ch)) {
      tokens.push({ type: 'operator', value: ch })
      index += 1
      continue
    }
    if (ch === '(') {
      tokens.push({ type: 'lparen', value: ch })
      index += 1
      continue
    }
    if (ch === ')') {
      tokens.push({ type: 'rparen', value: ch })
      index += 1
      continue
    }
    throw new Error(`unexpected character ${JSON.stringify(ch)} at ${index}`)
  }
  return tokens
}
