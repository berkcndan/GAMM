import assert from 'node:assert/strict'; import { test } from 'node:test'; import { alan } from '../../gamm/ui/js/ss.js';
test('seçilen parça görüntünün içinde kalır, yanlışlıkla tıklama seçim sayılmaz', () => { assert.deepEqual(alan([.5, .5, .5, .5], 1000, 600), [500, 300, 500, 300]); assert.equal(alan([.1, .1, .001, .001], 1000, 600), null); assert.equal(alan(null, 10, 10), null); });
