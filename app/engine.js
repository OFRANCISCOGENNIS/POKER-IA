/*
 * PokerMind AI — motor de cálculo 100% local.
 * Sem API, sem chave, sem rede: tudo roda no dispositivo.
 */
(function (global) {
  'use strict';

  const RANK_CHARS = '23456789TJQKA';
  const SUIT_CHARS = 'cdhs';
  const SUIT_SYMBOLS = { c: '♣', d: '♦', h: '♥', s: '♠' };

  // ---------- Cartas ----------
  // Carta = inteiro 0..51: (rank-2)*4 + naipe

  function cardId(rankChar, suitChar) {
    const r = RANK_CHARS.indexOf(rankChar.toUpperCase());
    const s = SUIT_CHARS.indexOf(suitChar.toLowerCase());
    if (r < 0 || s < 0) return -1;
    return r * 4 + s;
  }

  function parseCards(str) {
    const clean = (str || '').replace(/[\s,;]/g, '');
    if (clean.length % 2 !== 0) return null;
    const out = [];
    for (let i = 0; i < clean.length; i += 2) {
      const id = cardId(clean[i], clean[i + 1]);
      if (id < 0) return null;
      out.push(id);
    }
    if (new Set(out).size !== out.length) return null;
    return out;
  }

  function cardText(id) {
    return RANK_CHARS[id >> 2] + SUIT_SYMBOLS[SUIT_CHARS[id & 3]];
  }

  const rankOf = (id) => (id >> 2) + 2;
  const suitOf = (id) => id & 3;

  // ---------- Avaliador de 7 cartas ----------

  const HAND_CATEGORIES = [
    'Carta Alta', 'Par', 'Dois Pares', 'Trinca', 'Sequência',
    'Flush', 'Full House', 'Quadra', 'Straight Flush',
  ];

  function score(cat, a, b, c, d, e) {
    return ((((cat * 15 + (a || 0)) * 15 + (b || 0)) * 15 + (c || 0)) * 15 + (d || 0)) * 15 + (e || 0);
  }

  function straightHigh(present) {
    for (let hi = 14; hi >= 6; hi--) {
      let ok = true;
      for (let k = 0; k < 5; k++) if (!present[hi - k]) { ok = false; break; }
      if (ok) return hi;
    }
    if (present[14] && present[5] && present[4] && present[3] && present[2]) return 5;
    return 0;
  }

  function evaluate7(cards) {
    const rc = new Array(15).fill(0);
    const suitCount = [0, 0, 0, 0];
    const suitRanks = [[], [], [], []];
    for (const c of cards) {
      const r = rankOf(c), s = suitOf(c);
      rc[r]++; suitCount[s]++; suitRanks[s].push(r);
    }

    let flush = null;
    for (let s = 0; s < 4; s++) {
      if (suitCount[s] >= 5) flush = suitRanks[s].sort((a, b) => b - a);
    }
    if (flush) {
      const present = new Array(15).fill(false);
      for (const r of flush) present[r] = true;
      const sf = straightHigh(present);
      if (sf) return score(8, sf);
    }

    let quad = 0;
    const trips = [], pairs = [], singles = [];
    for (let r = 14; r >= 2; r--) {
      if (rc[r] === 4) quad = r;
      else if (rc[r] === 3) trips.push(r);
      else if (rc[r] === 2) pairs.push(r);
      else if (rc[r] === 1) singles.push(r);
    }

    if (quad) {
      let kick = 0;
      for (let r = 14; r >= 2; r--) if (r !== quad && rc[r] > 0) { kick = r; break; }
      return score(7, quad, kick);
    }
    if (trips.length && (pairs.length || trips.length > 1)) {
      const pr = trips.length > 1 ? Math.max(trips[1], pairs[0] || 0) : pairs[0];
      return score(6, trips[0], pr);
    }
    if (flush) return score(5, flush[0], flush[1], flush[2], flush[3], flush[4]);

    const present = new Array(15).fill(false);
    for (let r = 2; r <= 14; r++) present[r] = rc[r] > 0;
    const st = straightHigh(present);
    if (st) return score(4, st);

    if (trips.length) return score(3, trips[0], singles[0], singles[1]);
    if (pairs.length >= 2) {
      const kick = Math.max(pairs[2] || 0, singles[0] || 0);
      return score(2, pairs[0], pairs[1], kick);
    }
    if (pairs.length === 1) return score(1, pairs[0], singles[0], singles[1], singles[2]);
    return score(0, singles[0], singles[1], singles[2], singles[3], singles[4]);
  }

  const categoryOf = (sc) => Math.floor(sc / Math.pow(15, 5));

  // ---------- Parser de ranges ----------
  // Aceita: "AA", "TT+", "77-TT", "AKs", "AKo", "AK", "ATs+", "A2s-A5s",
  // combos exatos "AhKd" e "random".

  function combosForPair(r) {
    const out = [];
    for (let s1 = 0; s1 < 4; s1++) {
      for (let s2 = s1 + 1; s2 < 4; s2++) out.push([(r - 2) * 4 + s1, (r - 2) * 4 + s2]);
    }
    return out;
  }

  function combosForNonPair(hi, lo, type) {
    const out = [];
    for (let s1 = 0; s1 < 4; s1++) {
      for (let s2 = 0; s2 < 4; s2++) {
        const suited = s1 === s2;
        if (type === 's' && !suited) continue;
        if (type === 'o' && suited) continue;
        out.push([(hi - 2) * 4 + s1, (lo - 2) * 4 + s2]);
      }
    }
    return out;
  }

  function parseRange(str) {
    const tokens = (str || '').split(/[,;\s]+/).filter(Boolean);
    if (!tokens.length) throw new Error('Range vazio.');
    const combos = [];
    const seen = new Set();
    const add = (c) => {
      const key = Math.min(c[0], c[1]) * 52 + Math.max(c[0], c[1]);
      if (!seen.has(key)) { seen.add(key); combos.push(c); }
    };
    const addNonPair = (hi, lo, type) => combosForNonPair(hi, lo, type).forEach(add);
    const R = (ch) => RANK_CHARS.indexOf(ch.toUpperCase()) + 2;

    for (const raw of tokens) {
      const tok = raw.trim();
      const T = tok.toUpperCase();
      let m;

      if (T === 'RANDOM' || T === 'ANY' || T === '*') {
        for (let a = 0; a < 52; a++) for (let b = a + 1; b < 52; b++) add([a, b]);
        continue;
      }
      if (/^[2-9TJQKA][cdhs][2-9TJQKA][cdhs]$/i.test(tok)) {
        const cs = parseCards(tok);
        if (!cs) throw new Error('Combo inválido: "' + tok + '"');
        add([cs[0], cs[1]]);
        continue;
      }
      if ((m = T.match(/^([2-9TJQKA])\1(\+?)$/))) {
        const r = R(m[1]);
        const top = m[2] ? 14 : r;
        for (let rr = r; rr <= top; rr++) combosForPair(rr).forEach(add);
        continue;
      }
      if ((m = T.match(/^([2-9TJQKA])\1-([2-9TJQKA])\2$/))) {
        let a = R(m[1]), b = R(m[2]);
        if (a > b) [a, b] = [b, a];
        for (let rr = a; rr <= b; rr++) combosForPair(rr).forEach(add);
        continue;
      }
      if ((m = T.match(/^([2-9TJQKA])([2-9TJQKA])(S|O)?(\+?)$/))) {
        let hi = R(m[1]), lo = R(m[2]);
        if (hi === lo) throw new Error('Use "' + m[1] + m[1] + '" para pares: "' + tok + '"');
        if (hi < lo) [hi, lo] = [lo, hi];
        const type = m[3] ? m[3].toLowerCase() : 'b';
        if (m[4]) {
          for (let l = lo; l < hi; l++) addNonPair(hi, l, type);
        } else {
          addNonPair(hi, lo, type);
        }
        continue;
      }
      if ((m = T.match(/^([2-9TJQKA])([2-9TJQKA])(S|O)?-([2-9TJQKA])([2-9TJQKA])(S|O)?$/))) {
        const hi1 = R(m[1]), lo1 = R(m[2]), hi2 = R(m[4]), lo2 = R(m[5]);
        const type = (m[3] || m[6] || 'B').toLowerCase();
        if (hi1 === hi2 && hi1 !== lo1 && hi2 !== lo2) {
          const a = Math.min(lo1, lo2), b = Math.max(lo1, lo2);
          for (let l = a; l <= b; l++) addNonPair(hi1, l, type === 'b' ? 'b' : type);
          continue;
        }
        throw new Error('Intervalo não suportado: "' + tok + '" (use o mesmo rank alto, ex.: A2s-A5s)');
      }
      throw new Error('Não entendi o token de range: "' + tok + '"');
    }
    return combos;
  }

  // ---------- Equity Monte Carlo ----------

  function equityVsRange(hero, board, rangeCombos, iters) {
    const used = new Set([...hero, ...board]);
    const combos = rangeCombos.filter((c) => !used.has(c[0]) && !used.has(c[1]));
    if (!combos.length) {
      throw new Error('O range do vilão não tem nenhum combo possível (todas as cartas conflitam com as conhecidas).');
    }
    const base = [];
    for (let c = 0; c < 52; c++) if (!used.has(c)) base.push(c);
    const need = 5 - board.length;

    let win = 0, tie = 0, lose = 0;
    const catCounts = new Array(9).fill(0);

    for (let i = 0; i < iters; i++) {
      const combo = combos[(Math.random() * combos.length) | 0];
      const drawn = [];
      while (drawn.length < need) {
        const c = base[(Math.random() * base.length) | 0];
        if (c === combo[0] || c === combo[1] || drawn.indexOf(c) >= 0) continue;
        drawn.push(c);
      }
      const full = board.concat(drawn);
      const hs = evaluate7(hero.concat(full));
      const vs = evaluate7(combo.concat(full));
      if (hs > vs) win++;
      else if (hs === vs) tie++;
      else lose++;
      catCounts[categoryOf(vs)]++;
    }

    const equity = (win + tie / 2) / iters;
    // Margem de erro ~ desvio-padrão binomial em 95% de confiança.
    const marginPP = 1.96 * Math.sqrt(equity * (1 - equity) / iters) * 100;
    return {
      iters, combosUsed: combos.length,
      win: win / iters, tie: tie / iters, lose: lose / iters,
      equity, marginPP,
      villainCategories: catCounts.map((n, i) => ({ name: HAND_CATEGORIES[i], pct: n / iters })),
    };
  }

  // ---------- Pot odds / EV / MDF ----------

  function oddsAnalysis({ pot, call, outs, streetsLeft }) {
    const potOdds = call / (pot + call);            // equity mínima para o call
    const res = { potOdds, breakEvenPct: potOdds * 100 };
    if (outs != null && outs > 0) {
      // Regra de 2 e 4 — ESTIMATIVA, não valor exato.
      const eqPct = Math.min(outs * (streetsLeft === 2 ? 4 : 2), 100);
      const eq = eqPct / 100;
      res.equityEstimatePct = eqPct;
      res.evCall = eq * pot - (1 - eq) * call;      // EV = eq×pote − (1−eq)×call
      res.isPlusEV = res.evCall > 0;
    }
    const potBeforeBet = pot - call;
    if (potBeforeBet >= 0) {
      res.mdf = 1 - call / (call + potBeforeBet);   // MDF = 1 − bet/(bet+pote)
    }
    return res;
  }

  // ---------- ICM (Malmuth-Harville) ----------

  function icmEquity(stacks, payouts) {
    const n = stacks.length;
    if (n < 2) throw new Error('Informe pelo menos 2 stacks.');
    if (n > 10) throw new Error('Máximo de 10 jogadores para o cálculo exato de ICM.');
    const pay = payouts.slice(0, n);
    if (!pay.length) throw new Error('Informe pelo menos 1 prêmio.');
    const eq = new Array(n).fill(0);

    function rec(active, place, prob) {
      if (place >= pay.length || prob < 1e-10) return;
      let total = 0;
      for (const i of active) total += stacks[i];
      for (let k = 0; k < active.length; k++) {
        const i = active[k];
        const p = prob * stacks[i] / total;
        eq[i] += p * pay[place];
        if (active.length > 1 && place + 1 < pay.length) {
          rec(active.slice(0, k).concat(active.slice(k + 1)), place + 1, p);
        }
      }
    }
    rec([...Array(n).keys()], 0, 1);

    const totalChips = stacks.reduce((a, b) => a + b, 0);
    const totalPrize = pay.reduce((a, b) => a + b, 0);
    return stacks.map((s, i) => ({
      stack: s,
      chipPct: s / totalChips,
      icmValue: eq[i],
      chipEvValue: (s / totalChips) * totalPrize, // proporcional às fichas (Chip EV)
    }));
  }

  const API = {
    RANK_CHARS, SUIT_CHARS, HAND_CATEGORIES,
    parseCards, cardText, evaluate7, categoryOf,
    parseRange, equityVsRange, oddsAnalysis, icmEquity,
  };

  if (typeof module !== 'undefined' && module.exports) module.exports = API;
  else global.PokerEngine = API;
})(typeof window !== 'undefined' ? window : globalThis);
