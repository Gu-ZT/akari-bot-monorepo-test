const byId = id => document.getElementById(id);
const offline = location.protocol === 'file:';
const reduceMotion = matchMedia('(prefers-reduced-motion: reduce)');
const directions = ['front', 'front_right', 'right', 'back_right', 'back', 'back_left', 'left', 'front_left'];
const labels = ['正面', '右前', '右侧', '右后', '背面', '左后', '左侧', '左前'];
const faces = {
  smile:'微笑', happy:'开心', laugh:'大笑', surprise:'惊讶', shy:'害羞', puzzled:'疑惑', sad:'委屈',
  angry:'生气', sleepy:'困倦', wink:'单眼眨眼', question:'疑问', cry:'哭哭', love:'心动', sparkle:'星星眼',
  dizzy:'晕乎乎', think:'知识检索', eureka:'魔书灵感', glitch:'人偶故障', revive:'修复重启',
  proud:'猫嘴小得意', flustered:'羞窘冒烟', bloom:'花瓣绽放', panic:'笨拙慌张', hum:'哼歌律动',
  sneeze:'打喷嚏', soul_out:'灵魂出窍', yawn:'大懒腰哈欠', hmph:'傲娇哼一声',
  whistle:'吹口哨目移', giggle:'掩嘴偷笑', touched:'泪光感动',
  wave:'挥手打招呼', clap:'元气鼓掌', determined:'燃起干劲', eager:'兴奋搓手手',
  munch:'偷吃小点心', brainstorm:'头脑风暴演算', preen:'整理蝴蝶结',
  stare:'贴屏盯——', melt:'融化成水', twirl:'原地转圈圈', curtsy:'提裙行礼',
  knock_glass:'哈气敲屏幕', heart_toss:'魔法飞吻', paper_doll:'变薄纸片人',
  puff_cheeks:'鼓腮小河豚', loading_doll:'发条加载中'
};
const captions = {
  water:'给花浇水', mirror_in:'进入魔镜', mirror_out:'跃出魔镜', swing:'紫藤秋千',
  summon:'魔书传送', sip_tea:'茶馆品茶', cheer:'花瓣应援', reminisce:'记忆沙漏',
  book_portal_in:'魔书传送降临', petal_drop_in:'花瓣化形登场', clockwork_in:'发条齿轮显现',
  parasol_rain:'洋伞花雨荡入',
  bag_rummage:'翻找菱形小包', butterfly_play:'鼻尖停蝴蝶', windup_reboot:'发条上弦重启',
  paper_plane:'魔书折纸飞机',
  book_avalanche:'魔书叠叠乐', mirror_prank:'魔镜恶作剧', fishing_portal:'虚空垂钓',
  snack_summon:'召唤布丁塔', magnifier_hunt:'侦探放大镜',
  music_box:'八音盒人偶', starlight_lantern:'星愿折纸灯', flower_crown:'花环停彩蝶',
  dandelion_wish:'蒲公英许愿', ghost_sheet:'白布小幽灵',
  bubble_float_in:'泡泡飘落入场', book_portal_out:'跃入魔书退场', puddle_melt_out:'水珠消散退场',
  read:'翻书', peek:'墙后探头',
  angry:'生气', sleepy:'困倦', question:'疑问', cry:'哭哭', love:'心动', sparkle:'星星眼', dizzy:'晕乎乎',
  think:'知识检索', eureka:'魔书灵感', glitch:'人偶故障', revive:'修复重启',
  proud:'猫嘴小得意', flustered:'羞窘冒烟', bloom:'花瓣绽放', panic:'笨拙慌张', hum:'哼歌律动',
  sneeze:'打喷嚏', soul_out:'灵魂出窍', yawn:'大懒腰哈欠', hmph:'傲娇哼一声',
  whistle:'吹口哨目移', giggle:'掩嘴偷笑', touched:'泪光感动',
  wave:'挥手打招呼', clap:'元气鼓掌', determined:'燃起干劲', eager:'兴奋搓手手',
  munch:'偷吃小点心', brainstorm:'头脑风暴演算', preen:'整理蝴蝶结',
  stare:'贴屏盯——', melt:'融化成水', twirl:'原地转圈圈', curtsy:'提裙行礼',
  knock_glass:'哈气敲屏幕', heart_toss:'魔法飞吻', paper_doll:'变薄纸片人',
  puff_cheeks:'鼓腮小河豚', loading_doll:'发条加载中',
  walk_jump:'右走接跳', breathe_blink:'呼吸与眨眼', turn:'八向转身', reverse:'起步与反向', jump:'正面蹦跳',
  double_jump:'连续蹦跳', redirect:'空中改向', expressions:'全部表情', interrupt:'表情中断', walk_right:'向右走',
  walk_left:'向左走', back:'转背与回正', idle:'呼吸', blink:'眨眼', smile:'微笑', random:'随机动作'
};
const events = {contact:'脚落地', takeoff:'起跳', apex:'最高点', land:'双脚着地', recovered:'站稳'};
const oneShot = new Set([
  'mirror_in', 'mirror_out', 'book_portal_in', 'petal_drop_in', 'clockwork_in', 'parasol_rain',
  'bubble_float_in', 'book_portal_out', 'puddle_melt_out'
]);
const trio = [25, 50, 100];
const strips = new Map();
const clipSelect = byId('clip');
const faceSelect = byId('face');
const slider = byId('range');
const resolution = byId('resolution');
let motion = true, playing = !reduceMotion.matches, ready = false;
let size = 50, angle = 0, time = 0, last = 0, step = 40, seed = 7;
let catalog, active, stripTimer, currentMarker = -1;

async function imageAt(source) {
  const image = new Image();
  image.src = source;
  await image.decode();
  return image;
}

async function jsonAt(url, signal) {
  const response = await fetch(url, {signal});
  if (!response.ok) throw new Error(`${url} (${response.status})`);
  return response.json();
}

async function loadStrip(number) {
  if (strips.has(number)) return;
  const image = await imageAt(`/api/angles.png?size=${number}`);
  strips.set(number, image);
}

function still(number, index) {
  const sprite = [strips.get(number), number * index, 0, number, number];
  return {sprite, offset:[0,0], ground:groundRow(number)};
}

function params(number, choice) {
  return new URLSearchParams({size:number, clip:choice.name, face:choice.face, seed:choice.seed});
}

function frameTime() {
  return Math.floor(time / step) * step;
}

async function liveFrame(state) {
  const query = params(size, state.choice);
  query.set('time_ms', frameTime());
  const data = await jsonAt(`/api/frame?${query}`, state.controller.signal);
  const atlas = await imageAt(data.atlas);
  for (const sample of Object.values(data.samples)) sample.sprite = [atlas, ...sample.rect];
  return data;
}

async function requestFrame(state) {
  if (state.pending) return;
  state.pending = true;
  const revision = state.revision;
  try {
    const frame = await liveFrame(state);
    if (state !== active) return;
    state.pending = false;
    if (revision === state.revision && frame.size === size && (playing || frame.time_ms === frameTime())) {
      state.clip = frame;
      display(frame.time_ms);
    }
    if (frame.size !== size || frame.time_ms !== frameTime() || revision !== state.revision) paint();
  } catch (error) {
    if (state === active) showError(error);
  }
}

function selection() {
  return {name:clipSelect.value, face:faceSelect.value, seed};
}

function setPlaying(value) {
  playing = value;
  last = 0;
  byId('play').setAttribute('aria-label', value ? '暂停' : '播放');
  byId('play').querySelector('use').setAttribute('href', value ? '#pause' : '#start');
}

function updateOptions() {
  const random = clipSelect.value === 'random';
  const specified = random || clipSelect.value in faces || ['expressions','interrupt'].includes(clipSelect.value);
  faceSelect.disabled = specified;
  if (faceSelect.disabled) faceSelect.value = 'auto';
  byId('sequence').hidden = !motion || !random;
  byId('motionTools').hidden = !motion;
  byId('animate').setAttribute('aria-pressed', motion);
  byId('static').setAttribute('aria-pressed', !motion);
  byId('play').hidden = byId('speed').hidden = !motion;
  byId('step').hidden = motion;
  byId('pixels').value = size;
  resolution.value = size;
  resolution.setAttribute('aria-valuetext', `${size} × ${size} px`);
  byId('seed').value = seed;
  for (const button of byId('sizes').children) button.setAttribute('aria-pressed', Number(button.textContent) === size);
  byId('random').setAttribute('aria-pressed', random);
  if (!ready || !random || !motion) byId('title').textContent = motion ? captions[clipSelect.value] : labels[angle];
  const link = byId('download');
  const gif = byId('downloadGif');
  link.hidden = false;
  gif.hidden = !motion;
  link.querySelector('span').textContent = motion ? 'APNG' : '导出图片';
  if (motion) {
    const query = params(size, selection());
    const filename = `akari_${clipSelect.value}_${size}${random ? '_' + seed : ''}`;
    for (const [button, format] of [[link, 'apng'], [gif, 'gif']]) {
      button.href = `/api/animation.${format}?${query}`;
      button.download = `${filename}.${format}`;
      button.setAttribute('aria-label', `导出动画 ${format.toUpperCase()}`);
    }
  } else {
    link.href = `/api/angles.png?size=${size}&direction=${directions[angle]}`;
    link.download = `akari_${directions[angle]}_${size}.png`;
    link.removeAttribute('aria-label');
  }
}

function showMarkers(markers) {
  currentMarker = -1;
  byId('markers').replaceChildren(...markers.map(([moment, name, face], index) => {
    const button = document.createElement('button');
    const order = document.createElement('small');
    order.textContent = String(index + 1).padStart(2,'0');
    button.append(order, `${captions[name]} · ${faces[face]}`);
    button.onclick = () => seek(moment);
    return button;
  }));
}

function groundRow(number) {
  return Math.round(number <= 50 ? number - 1 : 49 + (number - 50) * 0.98);
}

function standingHeight(number) {
  return groundRow(number) + 1 - Math.round((number - 25) / 25);
}

function drawStrip() {
  byId('stripSize').textContent = `${size} × ${size} px`;
  Array.from(byId('angles').children).forEach((button, index) => {
    draw(button.firstChild, still(size, index), 95, 100, 100, 98, 0, false);
    button.setAttribute('aria-pressed', !motion && index === angle);
  });
}

function updateStrip() {
  clearTimeout(stripTimer);
  if (strips.has(size)) return drawStrip();
  const number = size;
  stripTimer = setTimeout(async () => {
    try {
      await loadStrip(number);
      if (size === number) drawStrip();
    } catch (error) {
      if (size === number) showError(error);
    }
  }, 80);
}

async function refresh() {
  ready = false;
  active?.controller.abort();
  clearTimeout(stripTimer);
  updateOptions();
  const state = {choice:selection(), controller:new AbortController(), revision:0};
  active = state;
  byId('loading').hidden = byId('error').hidden = true;
  byId('stage').setAttribute('aria-busy', true);
  byId('note').textContent = '正在生成…';
  byId('counter').textContent = '';
  byId('markers').replaceChildren();
  byId('progress').textContent = '';
  const delay = setTimeout(() => {if (active === state) byId('loading').hidden = false}, 160);
  try {
    if (motion) {
      state.clip = await liveFrame(state);
    } else {
      await Promise.all([...new Set([size, ...trio])].map(loadStrip));
    }
    if (active !== state) return;
    const clip = state.clip;
    slider.min = motion ? 0 : 25;
    slider.max = motion ? clip.duration_ms - step : 100;
    slider.step = motion ? step : 1;
    if (motion) time %= clip.duration_ms;
    showMarkers(clip?.markers || []);
    updateStrip();
    ready = true;
    last = 0;
    paint();
  } catch (error) {
    if (active === state) showError(error);
  } finally {
    clearTimeout(delay);
    if (active === state) {
      byId('loading').hidden = true;
      byId('stage').setAttribute('aria-busy', false);
    }
  }
}

function showError(error) {
  ready = false;
  console.error(error);
  byId('error').hidden = false;
  byId('loading').hidden = true;
  byId('note').textContent = '请确认 Python 预览服务正在运行。';
}

function sample(number) {
  if (!motion) return still(number, angle);
  return active.clip.samples[number];
}

function draw(canvas, frame, bodyHeight, width, height, baseline, margin, guide = true) {
  if (canvas.width !== width) canvas.width = width;
  if (canvas.height !== height) canvas.height = height;
  const context = canvas.getContext('2d');
  context.imageSmoothingEnabled = false;
  context.clearRect(0, 0, width, height);
  const scale = bodyHeight / standingHeight(size);
  const edge = Math.round(size * scale);
  const aboveGround = Math.round((frame.ground + 1) * scale);
  const travel = frame.travel_x ?? 0;
  const space = Math.max(0, (width - edge) / 2 - margin);
  const start = Math.round((width - edge) / 2 + Math.max(-space, Math.min(space, travel * scale)) + (frame.offset[0] - travel) * scale);
  const top = baseline - aboveGround + Math.round(frame.offset[1] * scale);
  const [image, sourceX, sourceY] = frame.sprite;
  context.drawImage(image, sourceX, sourceY, size, frame.ground + 1, start, top, edge, aboveGround);
  if (guide && byId('ground').checked) {
    context.fillStyle = '#cb87bc';
    context.fillRect(0, baseline, width, 1);
  }
}

function paint() {
  if (!ready) return;
  const moment = frameTime();
  if (motion && (active.clip.time_ms !== moment || active.clip.size !== size)) {
    requestFrame(active);
    return;
  }
  display(moment);
}

function display(moment) {
  const frame = sample(size), clip = active.clip;
  const stage = byId('stage');
  const fixed = Number(byId('zoom').value);
  const nativeHeight = standingHeight(size);
  const target = fixed ? nativeHeight * fixed : Math.floor(Math.min((stage.clientWidth - 24) * .7, (stage.clientHeight - 22) / 1.2));
  const edge = Math.round(size * target / nativeHeight);
  const margin = motion && ['random', 'swing'].includes(active.choice.name) ? Math.round(size * .1) : 0;
  const room = Math.ceil(margin * target / nativeHeight);
  const width = Math.max(stage.clientWidth - 24, edge + 2 * room);
  const height = Math.max(stage.clientHeight - 22, Math.ceil(edge * 1.12) + 2);
  const baseline = Math.round((height + (fixed ? edge : target) * 1.12) / 2) - 1;
  draw(byId('hero'), frame, target, width, height, baseline, room);
  const jump = Math.round(size * .12);
  for (const id of ['actual','inverse']) draw(byId(id), frame, nativeHeight, size + 2 * margin, size + jump + 2, frame.ground + 1 + jump, margin);
  const context = byId('trio').getContext('2d');
  context.clearRect(0, 0, 266, 128);
  trio.forEach((number, index) => {
    const other = sample(number);
    const across = other.offset[0] - (other.travel_x ?? 0);
    context.drawImage(...other.sprite, [12, 62, 146][index] + across, 115 - other.ground + other.offset[1], number, number);
  });
  byId('actualSize').textContent = `${size} × ${size} px`;
  byId('info').textContent = `${size} × ${size} px  /  ${Number((edge / size).toFixed(2))}×`;
  slider.value = motion ? moment : size;
  byId('clock').textContent = motion ? `${moment} / ${clip.duration_ms} ms` : `${size} × ${size} px`;
  if (!motion) {
    byId('note').textContent = `${labels[angle]} · ${size % 2 ? '单列中线' : '双列之间'}`;
    byId('counter').textContent = `中线 ${(size - 1) / 2} px`;
    return;
  }
  const cues = clip.events.filter(event => event.time_ms <= moment && event.time_ms > moment - 180).map(event => events[event.kind]);
  const choice = active.choice;
  let name = captions[choice.name], face = faces[choice.face];
  if (choice.name === 'expressions') face = faces[catalog.faces[Math.floor(moment / 1200)]];
  if (choice.name === 'random') {
    const index = clip.markers.findLastIndex(([start]) => start <= moment);
    const [, action, expression] = clip.markers[index];
    name = captions[action];
    face = faces[expression];
    byId('title').textContent = name;
    if (currentMarker !== index) {
      currentMarker = index;
      const count = catalog.faces.length;
      byId('progress').textContent = `第 ${seed % count + 1} / ${count} 组 · 第 ${index + 1} / ${clip.markers.length} 段`;
      Array.from(byId('markers').children).forEach((button, position) => button.setAttribute('aria-pressed', position === index));
    }
  }
  byId('note').textContent = [name, face, ...cues].filter(Boolean).join(' · ');
  byId('counter').textContent = `实时渲染 · ${1000 / step} fps`;
}

function changeSize(number) {
  if (!Number.isInteger(number) || number < 25 || number > 100) {
    byId('pixels').value = size;
    return;
  }
  if (size === number) return;
  size = number;
  if (!motion || !ready) return refresh();
  updateOptions();
  updateStrip();
  paint();
}

function mode(value) {
  motion = value;
  time = 0;
  setPlaying(motion && !reduceMotion.matches);
  refresh();
}

function seek(moment) {
  if (!ready) return;
  time = moment;
  last = 0;
  active.revision++;
  paint();
}

function advance(delta) {
  if (!ready) return;
  setPlaying(false);
  if (!motion) return changeSize(size + delta * Number(byId('step').value));
  const duration = active.clip.duration_ms;
  const target = frameTime() + step * delta;
  seek(oneShot.has(active.choice.name) ? Math.max(0, Math.min(target, duration - step)) : (target + duration) % duration);
}

function togglePlayback() {
  if (!playing && ready && motion && oneShot.has(active.choice.name) && frameTime() === active.clip.duration_ms - step) {
    seek(0);
  }
  setPlaying(!playing);
}

function rollSeed() {
  const count = catalog.faces.length;
  return Math.floor(Math.random() * Math.floor(2 ** 32 / count)) * count;
}

function nextSeed() {
  return (seed + 1) % catalog.faces.length && seed < 4294967295 ? seed + 1 : rollSeed();
}

function nextGroup() {
  shuffle(nextSeed());
}

function shuffle(value) {
  clipSelect.value = 'random';
  faceSelect.value = 'auto';
  seed = value;
  time = 0;
  setPlaying(true);
  refresh();
}

function tick(now) {
  if (ready && motion && playing && last) {
    const before = Math.floor(time / step);
    const duration = active.clip.duration_ms;
    time += (now - last) * Number(byId('speed').value);
    if (time >= duration && oneShot.has(active.choice.name)) {
      setPlaying(false);
      seek(duration - step);
    } else if (time >= duration && clipSelect.value === 'random' && byId('autoNext').checked) {
      nextGroup();
    } else {
      time %= duration;
      if (Math.floor(time / step) !== before) paint();
    }
  }
  last = now;
  requestAnimationFrame(tick);
}

function setupOffline() {
  byId('connection').textContent = '离线模式';
  byId('connection').classList.remove('live');
  byId('offline').hidden = false;
  byId('loading').hidden = true;
  byId('error').hidden = true;
  byId('title').textContent = '静态预览';
  byId('note').textContent = '请启动 preview.py 交互查看动作与表情，或查看页面底部的静态一览图。';
  byId('counter').textContent = '未连接预览服务';
  byId('clock').textContent = '';
  const icon = document.querySelector('h1 img');
  if (icon) icon.src = '../akari_50.png';
  for (const control of document.querySelectorAll('main button, main select, main input')) {
    control.disabled = true;
  }
}

async function setup() {
  if (offline) {
    setupOffline();
    return;
  }
  catalog = await jsonAt('/api/catalog');
  step = catalog.step_ms;
  byId('connection').textContent = 'Python 已连接';
  byId('connection').classList.add('live');
  byId('offline').hidden = true;
  for (const [value, label] of Object.entries(captions)) {
    if (catalog.clips.includes(value)) clipSelect.add(new Option(label, value));
  }
  for (const name of catalog.faces) faceSelect.add(new Option(faces[name], name));
  labels.forEach((label, index) => {
    const button = document.createElement('button'), canvas = document.createElement('canvas');
    canvas.width = canvas.height = 100;
    button.append(canvas, label);
    button.onclick = () => {angle = index; mode(false)};
    byId('angles').append(button);
  });
  for (const button of byId('sizes').children) button.onclick = () => changeSize(Number(button.textContent));
  resolution.oninput = () => changeSize(resolution.valueAsNumber);
  byId('pixels').oninput = event => {
    const input = event.target;
    if (input.value && input.validity.valid && input.valueAsNumber !== size) changeSize(input.valueAsNumber);
  };
  byId('pixels').onblur = event => {event.target.value = size};
  byId('animate').onclick = () => mode(true);
  byId('static').onclick = () => mode(false);
  clipSelect.onchange = faceSelect.onchange = () => {
    if (clipSelect.value === 'random') return shuffle(rollSeed());
    time = 0;
    setPlaying(!reduceMotion.matches);
    refresh();
  };
  byId('random').onclick = () => shuffle(rollSeed());
  byId('shuffleAgain').onclick = nextGroup;
  byId('replay').onclick = () => {if (ready) {setPlaying(true); seek(0)}};
  byId('seed').onchange = byId('seed').onblur = event => {
    if (event.target.value && event.target.validity.valid && event.target.valueAsNumber !== seed) shuffle(event.target.valueAsNumber);
    else event.target.value = seed;
  };
  byId('prev').onclick = () => advance(-1);
  byId('next').onclick = () => advance(1);
  byId('play').onclick = togglePlayback;
  byId('ground').onchange = byId('zoom').onchange = paint;
  byId('theme').onclick = () => byId('theme').setAttribute('aria-pressed', byId('stage').classList.toggle('light'));
  slider.oninput = () => {
    setPlaying(false);
    if (motion) seek(Number(slider.value));
    else changeSize(Number(slider.value));
  };
  document.addEventListener('keydown', event => {
    if (event.target.matches('input, select, button, a') || event.altKey || event.metaKey || event.ctrlKey) return;
    if (event.key === ' ' && motion) togglePlayback();
    else if (event.key === 'ArrowLeft') advance(-1);
    else if (event.key === 'ArrowRight') advance(1);
    else return;
    event.preventDefault();
  });
  document.addEventListener('visibilitychange', () => {last = 0});
  new ResizeObserver(paint).observe(byId('stage'));
  setPlaying(playing);
  await refresh();
  requestAnimationFrame(tick);
}

byId('retry').onclick = () => catalog ? refresh() : location.reload();
setup().catch(showError);
