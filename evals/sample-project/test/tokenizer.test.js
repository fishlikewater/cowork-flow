import { test } from 'node:test'
import assert from 'node:assert/strict'

import { tokenize } from '../src/tokenizer.js'

test('tokenize reads numbers, operators and parens', () => {
  assert.deepEqual(tokenize('1+2*3'), [
    { type: 'number', value: '1' },
    { type: 'operator', value: '+' },
    {type: 'number', value: '2' },
    { type: 'operator', value: '*' },
    { type: 'number', value: '3' },
  ])
})

test('tokenize keeps parens and skips spaces', () => {
  assert.deepEqual(tokenize('(1 + 2) * 3'), [
    { type: 'lparen', value: '(' },
    { type: 'number', value: '1' },
    { type: 'operator', value: '+' },
    { type: 'number', value: '2' },
    { type: 'rparen', value: ')' },
    { type: 'operator', value: '*' },
    { type: 'number', value: '3' },
  ])
})

test('tokenize rejects unknown characters', () => {
  assert.throws(() => tokenize('1 + a'), /unexpected character/)
})
