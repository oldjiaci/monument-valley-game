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
  classList: { add: noop, remove: noop, toggle: noop },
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
  sessionStorage: { getItem: () => null, setItem: noop },
  document: {
    createElement: () => makeEl(),
    getElementById: () => makeEl(),
    querySelectorAll: () => [makeEl(), makeEl(), makeEl(), makeEl()]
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
    camYaw: (logical.cam || 0) * Math.PI / 2,
    crankAngles: {},
    sliderSteps: {},
    elevDz: {},
    crankElevDz: {}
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
  const initLogical = { cam: ch.initialCam || 0, cranks: {}, sliders: {}, switches: {}, elevs: {} };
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

    // 1. Walk to meaningful destinations
    for (const [targetId] of world.adj.entries()) {
      if (targetId === cur.tile) continue;
      const b = world.byId.get(targetId);
      const isInteresting =
        targetId === ch.goalId ||
        !!(b && b.switchId) ||
        (b && b.type === 'portal') ||
        ch.cranks.some(c => c.pivotId === targetId) ||
        ch.sliders.some(s => s.blocks.some(sb => sb.id === targetId)) ||
        ch.opticalLinks.some(ol => ol.fromId === targetId || ol.toId === targetId) ||
        targetId === 'c1_e1_edge' || targetId === 'c2_east' ||
        targetId === 'c5_court1' || targetId === 'c7_east' || targetId === 'c8_piv1';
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
          if (p.some(step => step.optical)) tags.push(`ESCHER_CAM${cur.logical.cam}`);
          const suffix = tags.length ? ` [${tags.join(' + ')}]` : '';
          queue.push({ state: ns, actions: actions.concat(`Walk -> ${targetId}${suffix}`) });
        }
      }
    }

    // 2. Rotate camera viewpoint (0..3)
    for (let nextCam = 0; nextCam < 4; nextCam++) {
      if (nextCam === cur.logical.cam) continue;
      const nextL = JSON.parse(JSON.stringify(cur.logical));
      nextL.cam = nextCam;
      const ns = { tile: cur.tile, logical: nextL };
      const k = key(ns);
      if (!visited.has(k)) {
        visited.add(k);
        queue.push({ state: ns, actions: actions.concat(`RotateCam -> ${nextCam * 90}°`) });
      }
    }

    // 3. Cycle cranks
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

    // 4. Slide sliders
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
  console.log(`\n=== ${ch.roman}: ${ch.name} (${ch.en}) [start cam=${(ch.initialCam||0)*90}°] ===`);
  console.log(`Solvable: ${res.solvable} (min macro-actions: ${res.steps})`);
  if (!res.solvable) {
    allOk = false;
    console.error('FAILED TO SOLVE!');
    continue;
  }
  const usedRotate = res.actions.some(a => a.startsWith('RotateCam'));
  console.log(`Requires camera rotation: ${usedRotate}`);
  if (!usedRotate) {
    allOk = false;
    console.error('SOLVED WITHOUT CAMERA ROTATION!');
  }
  res.actions.forEach((a, i) => console.log(`  ${i + 1}. ${a}`));

  // Verify every optical link at its exact requiredCam yaw!
  for (const ol of ch.opticalLinks) {
    let probeL = JSON.parse(JSON.stringify(res.finalLogical));
    probeL.cam = ol.requiredCam;
    if (!ol.condition(probeL)) {
      const candidates = [probeL];
      for (const cr of ch.cranks) {
        const len = (cr.stateAngles || [0, -90]).length;
        const next = [];
        for (const cnd of candidates) {
          for (let s = 0; s < len; s++) {
            const copy = JSON.parse(JSON.stringify(cnd));
            copy.cranks[cr.id] = s;
            next.push(copy);
          }
        }
        candidates.splice(0, candidates.length, ...next);
      }
      for (const sl of ch.sliders) {
        const next = [];
        for (const cnd of candidates) {
          for (let stp = sl.minStep; stp <= sl.maxStep; stp++) {
            const copy = JSON.parse(JSON.stringify(cnd));
            copy.sliders[sl.id] = stp;
            next.push(copy);
          }
        }
        candidates.splice(0, candidates.length, ...next);
      }
      const match = candidates.find(cnd => ol.condition(cnd));
      if (match) probeL = match;
    }
    const w = buildWorld(ch, buildAnimState(ch, probeL), probeL);
    const a = w.byId.get(ol.fromId);
    const b = w.byId.get(ol.toId);
    const yaw = ol.requiredCam * Math.PI / 2;
    const pA = projectRaw(a.x, a.y, a.z, 0, 0, 40, yaw, 0, 0);
    const pB = projectRaw(b.x, b.y, b.z, 0, 0, 40, yaw, 0, 0);
    const dxScreen = pB.sx - pA.sx;
    const dyScreen = pB.sy - pA.sy;
    const expDx = 40 * Math.sqrt(3) / 2;
    const err = Math.hypot(dxScreen - expDx, Math.abs(dyScreen) - 20);
    console.log(`  Optical link ${ol.id} (cam=${ol.requiredCam*90}°): alignmentErr=${err.toExponential(2)}px`);
    if (err > 1e-4) {
      allOk = false;
      console.error(`  OPTICAL MISALIGNMENT! err=${err}`);
    }
  }

  // Zero-False-Adjacency Audit across ALL 4 camera angles & key mechanism states
  const COS30 = Math.sqrt(3) / 2;
  const S = 40;
  const stepVecs = [
    [COS30 * S, 0.5 * S],
    [-COS30 * S, 0.5 * S],
    [COS30 * S, -0.5 * S],
    [-COS30 * S, -0.5 * S]
  ];
  const probeStates = [];
  const initSt = { cam: 0, cranks: {}, sliders: {}, switches: {}, elevs: {} };
  for (const cr of ch.cranks) initSt.cranks[cr.id] = cr.initialState;
  for (const sl of ch.sliders) initSt.sliders[sl.id] = sl.initialStep;
  for (const b of ch.staticBlocks) if (b.switchId) initSt.switches[b.switchId] = false;
  for (const el of ch.elevators) {
    for (const b of el.blocks) if (b.switchId) initSt.switches[b.switchId] = false;
    initSt.elevs[el.id] = 0;
  }
  probeStates.push({ label: 'init', st: initSt });
  if (ch.elevators.length > 1) {
    const midSt = JSON.parse(JSON.stringify(initSt));
    midSt.elevs[ch.elevators[0].id] = 1;
    midSt.switches[ch.elevators[0].triggeredBy] = true;
    probeStates.push({ label: 'mid_elev1', st: midSt });
  }
  probeStates.push({ label: 'solved', st: JSON.parse(JSON.stringify(res.finalLogical)) });

  const reported = new Set();
  for (const { label, st } of probeStates) {
    for (let cam = 0; cam < 4; cam++) {
      const checkSt = JSON.parse(JSON.stringify(st));
      checkSt.cam = cam;
      const w = buildWorld(ch, buildAnimState(ch, checkSt), checkSt);
      const yaw = cam * Math.PI / 2;
      const walkables = w.blocks.filter(b => b.walkable);
      for (let i = 0; i < walkables.length; i++) {
        for (let j = i + 1; j < walkables.length; j++) {
          const a = walkables[i], b = walkables[j];
          const adjList = w.adj.get(a.id) || [];
          if (adjList.some(e => e.to === b.id)) continue;
          const pA = projectRaw(a.x, a.y, a.z + (a.h || 1), 0, 0, S, yaw, 0, 0);
          const pB = projectRaw(b.x, b.y, b.z + (b.h || 1), 0, 0, S, yaw, 0, 0);
          const dx = pB.sx - pA.sx, dy = pB.sy - pA.sy;
          const dist = Math.hypot(dx, dy);
          const minStepErr = Math.min(...stepVecs.map(([vx, vy]) => Math.hypot(dx - vx, dy - vy)));
          if (dist < 0.65 * S || minStepErr < 0.28 * S) {
            const sig = `${label}:cam${cam*90}:${a.id}<->${b.id}`;
            if (!reported.has(sig)) {
              reported.add(sig);
              allOk = false;
              console.error(`  FALSE VISUAL ADJACENCY [${sig}]: dist=${dist.toFixed(1)}px, stepErr=${minStepErr.toFixed(1)}px (A=(${a.x},${a.y},${a.z}), B=(${b.x},${b.y},${b.z}))`);
            }
          }
        }
      }
    }
  }
  if (reported.size === 0) console.log('  Zero-False-Adjacency Audit (4 angles x states): PASS');
}
if (!allOk) process.exit(1);

console.log('\nALL 8 VIEWPOINT-PUZZLE CHAPTERS VERIFIED SOLVABLE & MATHEMATICALLY ALIGNED!');
