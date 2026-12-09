import fs from 'node:fs';
import vm from 'node:vm';

const html = fs.readFileSync('index.html', 'utf8');
const match = html.match(/<script>([\s\S]*?)<\/script>/);
if (!match) throw new Error('Could not find <script> in index.html');

const noop = () => {};
const mockCtx = new Proxy({}, {
  get(_, prop) {
    if (prop === 'createImageData') return (w, h) => ({ data: new Uint8ClampedArray(w * h * 4) });
    if (prop === 'createLinearGradient' || prop === 'createRadialGradient') return () => ({ addColorStop: noop });
    return noop;
  }
});
const makeEl = () => ({
  style: {},
  classList: { add: noop, remove: noop },
  addEventListener: noop,
  appendChild: noop,
  getContext: () => mockCtx,
  getBoundingClientRect: () => ({ left: 0, top: 0 }),
  innerHTML: '',
  textContent: ''
});

const sandbox = {
  console, Math, Array, Object, Set, Map, JSON, Promise, Number, String, Boolean,
  URLSearchParams: class { get() { return null; } },
  document: {
    createElement: () => makeEl(),
    getElementById: () => makeEl()
  },
  window: {
    innerWidth: 520,
    innerHeight: 932,
    devicePixelRatio: 2,
    location: { search: '' },
    addEventListener: noop
  },
  performance: { now: () => 0 },
  requestAnimationFrame: noop,
  setTimeout: noop,
  clearTimeout: noop
};
sandbox.window.window = sandbox.window;

vm.runInNewContext(match[1], sandbox);
const { CHAPTERS, buildWorld, findPath, projectRaw } = sandbox.window.__GAME_DEBUG__;

function buildAnimState(ch, logical) {
  const anim = {
    crankAngles: {},
    sliderSteps: {},
    elevDz: {},
    crankElevDz: {},
    logical
  };
  for (const cr of ch.cranks) {
    const angs = cr.stateAngles || [0, -90];
    anim.crankAngles[cr.id] = angs[logical.cranks[cr.id]];
    if (cr.dzElevator) {
      anim.crankElevDz[cr.id] = logical.switches[cr.dzElevator.triggeredBy] ? cr.dzElevator.dzActive : 0;
    }
  }
  for (const sl of ch.sliders) {
    anim.sliderSteps[sl.id] = logical.sliders[sl.id];
  }
  for (const el of ch.elevators) {
    anim.elevDz[el.id] = logical.elevs[el.id] ? el.dzActive : 0;
  }
  return anim;
}

function solveChapter(ch) {
  const initLogical = { cranks: {}, sliders: {}, switches: {}, elevs: {} };
  for (const cr of ch.cranks) initLogical.cranks[cr.id] = cr.initialState;
  for (const sl of ch.sliders) initLogical.sliders[sl.id] = sl.initialStep;
  for (const b of ch.staticBlocks) if (b.switchId) initLogical.switches[b.switchId] = false;
  for (const el of ch.elevators) {
    for (const b of el.blocks) if (b.switchId) initLogical.switches[b.switchId] = false;
    initLogical.elevs[el.id] = 0;
  }

  const startState = { tile: ch.startId, logical: initLogical };
  const key = (s) => JSON.stringify([s.tile, s.logical]);

  const queue = [{ state: startState, actions: [] }];
  const visited = new Set([key(startState)]);

  while (queue.length > 0) {
    const { state: cur, actions } = queue.shift();
    if (cur.tile === ch.goalId) {
      return { solvable: true, steps: actions.length, actions, finalLogical: cur.logical };
    }

    const anim = buildAnimState(ch, cur.logical);
    const world = buildWorld(ch, anim, cur.logical);

    // 1. Walk to meaningful tiles (goal, switches, portals, crank pivots, sliders, ledges)
    for (const [targetId] of world.adj.entries()) {
      if (targetId === cur.tile) continue;
      const b = world.byId.get(targetId);
      const isInteresting =
        targetId === ch.goalId ||
        !!(b && b.switchId) ||
        (b && b.type === 'portal') ||
        ch.cranks.some(c => c.pivotId === targetId) ||
        ch.sliders.some(s => s.blocks.some(sb => sb.id === targetId)) ||
        targetId === 'c5_court';
      if (!isInteresting) continue;

      const p = findPath(world.adj, cur.tile, targetId);
      if (p) {
        const nextL = JSON.parse(JSON.stringify(cur.logical));
        if (b && b.switchId) nextL.switches[b.switchId] = true;
        for (const el of ch.elevators) nextL.elevs[el.id] = nextL.switches[el.triggeredBy] ? 1 : 0;

        const ns = { tile: targetId, logical: nextL };
        const k = key(ns);
        if (!visited.has(k)) {
          visited.add(k);
          const tags = [];
          if (p.some(step => step.portal)) tags.push('PORTAL');
          if (p.some(step => step.optical)) tags.push('ESCHER OPTICAL BRIDGE');
          const suffix = tags.length ? ` [${tags.join(' + ')}]` : '';
          queue.push({ state: ns, actions: actions.concat(`Walk -> ${targetId}${suffix}`) });
        }
      }
    }

    // 2. Cycle cranks
    for (const cr of ch.cranks) {
      if (cr.arms.some(a => a.id === cur.tile)) continue;
      const numStates = (cr.stateAngles || [0, -90]).length;
      for (let st = 0; st < numStates; st++) {
        if (st === cur.logical.cranks[cr.id]) continue;
        const nextL = JSON.parse(JSON.stringify(cur.logical));
        nextL.cranks[cr.id] = st;
        const ns = { tile: cur.tile, logical: nextL };
        const k = key(ns);
        if (!visited.has(k)) {
          visited.add(k);
          queue.push({ state: ns, actions: actions.concat(`Crank(${cr.id}) -> state ${st}`) });
        }
      }
    }

    // 3. Slide sliders
    for (const sl of ch.sliders) {
      for (let stp = sl.minStep; stp <= sl.maxStep; stp++) {
        if (stp === cur.logical.sliders[sl.id]) continue;
        const nextL = JSON.parse(JSON.stringify(cur.logical));
        nextL.sliders[sl.id] = stp;
        const ns = { tile: cur.tile, logical: nextL };
        const k = key(ns);
        if (!visited.has(k)) {
          visited.add(k);
          queue.push({ state: ns, actions: actions.concat(`Slider(${sl.id}) -> step ${stp}`) });
        }
      }
    }
  }
  return { solvable: false };
}

let allOk = true;
for (const ch of CHAPTERS) {
  const res = solveChapter(ch);
  console.log(`\n=== ${ch.roman}: ${ch.name} (${ch.en}) ===`);
  console.log(`Solvable: ${res.solvable} (min macro-actions: ${res.steps})`);
  if (!res.solvable) {
    allOk = false;
    console.error('FAILED TO SOLVE!');
    continue;
  }
  res.actions.forEach((a, i) => console.log(`  ${i + 1}. ${a}`));

  // Verify every optical link mathematically (+x Escher shift: Δsx = +COS30*S, Δsy = +0.5*S)
  for (const ol of ch.opticalLinks) {
    // Construct a logical state satisfying ol.condition
    let probeL = JSON.parse(JSON.stringify(res.finalLogical));
    // Search crank/slider values so ol.condition(probeL) is true
    if (!ol.condition(probeL)) {
      for (const cr of ch.cranks) {
        const len = (cr.stateAngles || [0, -90]).length;
        for (let s = 0; s < len; s++) {
          const cand = JSON.parse(JSON.stringify(probeL));
          cand.cranks[cr.id] = s;
          if (ol.condition(cand)) { probeL = cand; break; }
        }
      }
    }
    const w = buildWorld(ch, buildAnimState(ch, probeL), probeL);
    const a = w.byId.get(ol.fromId);
    const b = w.byId.get(ol.toId);
    const pA = projectRaw(a.x, a.y, a.z, 0, 0, 40);
    const pB = projectRaw(b.x, b.y, b.z, 0, 0, 40);
    const dxScreen = pB.sx - pA.sx;
    const dyScreen = pB.sy - pA.sy;
    const expDx = 40 * Math.sqrt(3) / 2;
    const err = Math.hypot(dxScreen - expDx, Math.abs(dyScreen) - 20);
    console.log(`  Optical link ${ol.id}: a=(${a.x.toFixed(1)},${a.y.toFixed(1)},${a.z}) b=(${b.x},${b.y},${b.z}) alignmentErr=${err.toExponential(2)}px`);
    if (err > 1e-4) {
      allOk = false;
      console.error(`  OPTICAL MISALIGNMENT! err=${err}`);
    }
  }
}

if (!allOk) process.exit(1);
console.log('\nALL 5 REDESIGNED CHAPTERS VERIFIED SOLVABLE & MATHEMATICALLY ALIGNED!');
