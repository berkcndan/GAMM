// Motor arka planda düşünür; tahta donmaz.
import { Chess, choose, review } from './chess.js';
onmessage = ({ data: { id, op, fen, move, level } }) => {
  const g = new Chess(fen);
  try { postMessage({ id, ok: op === 'move' ? choose(g, level) : review(g, g.legal().find((m) => m.from === move.from && m.to === move.to && m.promo === move.promo)) }); } catch (e) { postMessage({ id, error: e.message }); }
};
