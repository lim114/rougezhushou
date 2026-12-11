"use strict";
window.rougeReaders.battle = (main, page, saved, api) => {
  const add = api.element;
  const root = add(main, "div");
  root.className = "battle-page";
  const local = {...saved, open: {...saved.open}};
  const action = (parent, label, onClick, id) => {
    const button = add(parent, "button", label);
    button.type = "button";
    if (id) button.id = id;
    button.onclick = onClick;
    return button;
  };
  const select = (parent, label, id, choices) => {
    const field = add(parent, "label", label);
    const control = add(field, "select");
    control.id = id;
    options(control, choices);
    return control;
  };
  function options(control, choices) {
    control.replaceChildren();
    for (const [value, label] of choices) add(control, "option", label).value = value;
  }
  const set = (control, value, fallback = "") => {
    const found = [...control.options].some(option => option.value === String(value));
    control.value = found ? value : fallback;
  };
  const persist = () => api.remember({...local, open: {...local.open}});
  const details = (parent, key, label, initial = false) => {
    const node = add(parent, "details");
    node.dataset.key = key;
    add(node, "summary", label);
    node.open = local.open[key] ?? initial;
    node.ontoggle = () => { local.open[key] = node.open; persist(); };
    return node;
  };
  const asset = value => "rouge://asset/" + value;

  const controlsTop = add(root, "div");
  controlsTop.className = "battle-primary-controls";
  const relicLabel = add(controlsTop, "label");
  relicLabel.className = "battle-relic-toggle";
  const relicToggle = add(relicLabel, "input");
  relicToggle.type = "checkbox";
  relicToggle.id = "battle-enemy-relics";
  relicToggle.checked = page.include_enemy_relics;
  add(relicLabel, "span", "带入本局已核验敌方藏品");
  relicToggle.onchange = () => {
    persist();
    api.request("enemy-relics", relicToggle.checked, result => {
      if (!result) relicToggle.checked = page.include_enemy_relics;
    });
  };

  const heading = add(root, "div");
  heading.className = "battle-heading";
  const titles = add(heading, "div");
  add(titles, "h1", page.title);
  const badges = add(titles, "div");
  badges.className = "battle-badges";
  for (const title of new Set([page.floor, page.mode, page.kind])) add(badges, "span", title);
  const links = add(heading, "div");
  links.className = "battle-links";
  if (page.tomimi) action(links, "Tomimi", () => api.activate("tomimi"));
  if (page.prts) action(links, page.prts_ember_trail ? "PRTS · 熄日余径" : "PRTS · 关卡条目",
    () => api.activate("prts"));
  if (page.pair) action(links, page.mode === "紧急作战" ? "切换普通" : "切换紧急",
    () => api.activate("pair"), "battle-pair");
  const environment = add(root, "div");
  environment.className = "battle-environment";
  const gradeLabel = page.run_grade ?? "未读";
  add(environment, "div", "本局已读  保密等级 " + gradeLabel + "  ·  区域 " + page.zone);
  if (!page.tomimi && page.prts_ember_trail) {
    add(environment, "div", "Tomimi 暂无此配置。可查阅本页或 PRTS 的熄日余径条目。");
  }
  const grade = select(environment, "模拟预览", "battle-grade",
    [["", "沿用本局已读"], ...page.grades.map(value => [value, "保密等级 " + value])]);
  grade.value = page.grade ?? "";
  grade.onchange = () => {
    persist();
    api.request("difficulty", grade.value === "" ? null : Number(grade.value), result => {
      if (!result) grade.value = page.grade ?? "";
    });
  };
  const map = details(root, "battle-map", "地图与敌人路线", true);
  map.id = "battle-map";
  const controls = add(map, "div");
  controls.className = "battle-controls";
  const playback = page.playback;
  const enemies = new Map(page.enemies.map(row => [row.key, row]));
  const groups = Object.entries(playback.groups);
  const group = select(controls, "出怪", "battle-group",
    [...groups, ["extra", "额外路线（独立参考）"]].filter(([key]) => key !== "extra" || playback.extra.length));
  set(group, local.group, groups[0]?.[0] ?? (playback.extra.length ? "extra" : ""));
  const enemy = select(controls, "敌人", "battle-enemy",
    [["", "全部"], ...page.enemies.map(row => [row.key, row.name + " · " + row.reference])]);
  set(enemy, local.enemy);
  const route = select(controls, "出怪条目或行程", "battle-route", []);
  const legend = add(map, "div", "地面　高台　禁部署　坑／红门入口／蓝门目标　◇ 预置装置");
  legend.className = "battle-legend";
  const canvas = add(map, "canvas");
  canvas.id = "battle-canvas";
  canvas.setAttribute("aria-label", "关卡地形与名义格点路线");
  const grid = page.grid;
  const side = 43;
  canvas.width = grid[0].length * side;
  canvas.height = grid.length * side;
  const ctx = canvas.getContext("2d");
  const tools = add(map, "div");
  tools.className = "battle-transport";
  const play = action(tools, "播放", () => running ? pause() : start(), "battle-play");
  const speed = select(tools, "倍速", "battle-speed",
    [0.5, 1, 2, 4].map(value => [value, value + "x"]));
  set(speed, local.speed, "1");
  const scrub = add(tools, "input");
  scrub.type = "range";
  scrub.id = "battle-time";
  scrub.min = "0";
  scrub.step = "0.01";
  scrub.setAttribute("aria-label", "演示时间轴");
  const clock = add(tools, "output");
  clock.htmlFor = scrub.id;
  const waiting = add(map, "div");
  waiting.id = "battle-waiting";
  waiting.setAttribute("aria-live", "off");
  const scope = add(map, "p", "名义格点路径示意（依据关卡表检查点与固定等待秒数推演；清场触发时点、随机分支抽取与局内连续寻路偏移以实际对局为准）。演示轴按各出怪片段分别起算。格点切换使用显示节奏，计时门槛保留原始条件。");
  scope.className = "battle-scope";
  const mapActions = add(map, "div");
  mapActions.className = "battle-links";
  if (page.map_image) action(mapActions, "查看关卡原图", () => api.enlarge(asset(page.map_image)));
  action(mapActions, "打开原生固定地图格子", () => api.activate("map"), "battle-native-map");
  const conditions = details(map, "battle-conditions", "所选行程的原始条件");
  const readable = add(conditions, "div");
  const raw = add(conditions, "pre");

  const rgba = ["#6ae0df", "#ffbf70", "#b0a9f6", "#b7dc8f", "#8fbdfa"];
  const xy = ({col, row}) => [(col + 0.5) * side, (row + 0.5) * side];
  function mapBase() {
    for (const [row, line] of grid.entries()) {
      for (const [col, tile] of line.entries()) {
        ctx.fillStyle = tile.color;
        ctx.fillRect(col * side, row * side, side - 1, side - 1);
        if (tile.label) {
          ctx.fillStyle = "#f3f6f8";
          ctx.font = "11px Microsoft YaHei UI";
          ctx.textAlign = "left";
          ctx.fillText(tile.label, col * side + 3, row * side + 13);
        }
      }
    }
    for (const obj of page.objects) {
      if (!obj.cell) continue;
      const [x, y] = xy(obj.cell);
      ctx.fillStyle = "#ffca79";
      ctx.font = "20px sans-serif";
      ctx.textAlign = "center";
      ctx.fillText(obj.hidden ? "◇" : "◆", x, y + 6);
    }
  }
  function point(cell, color, radius, mark) {
    if (!cell) return;
    const [x, y] = xy(cell);
    ctx.beginPath();
    ctx.arc(x, y, radius, 0, Math.PI * 2);
    ctx.fillStyle = color;
    ctx.fill();
    ctx.strokeStyle = "#182125";
    ctx.stroke();
    if (mark) {
      ctx.font = "bold 11px Microsoft YaHei UI";
      ctx.textAlign = "center";
      ctx.fillStyle = "#131a20";
      ctx.fillText(mark, x, y + 4);
    }
  }
  function drawRoute(path, color) {
    if (path.connect) {
      ctx.setLineDash([5, 4]);
      ctx.lineWidth = 2;
      ctx.strokeStyle = color;
      let previous = null;
      for (const step of path.steps) {
        if (step.kind === "DISAPPEAR" || step.kind === "APPEAR_AT_POS") previous = null;
        if (!["START", "END", "MOVE", "APPEAR_AT_POS"].includes(step.kind)) continue;
        if (previous && step.cell) {
          ctx.beginPath();
          ctx.moveTo(...xy(previous));
          ctx.lineTo(...xy(step.cell));
          ctx.stroke();
        }
        previous = step.cell;
      }
      ctx.setLineDash([]);
    }
    point(path.start, color, 8, "起");
    point(path.end, color, 8, "终");
  }
  let time = 0, duration = 0, tracks = [], declarations = [], running = false;
  let frame, last, lastSaved = 0;
  function draw() {
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    mapBase();
    const messages = new Set();
    for (const [index, track] of tracks.entries()) {
      const {path, at, interval, count, name} = track;
      const color = rgba[index % rgba.length];
      drawRoute(path, color);
      for (let instance = 0; instance < count; instance++) {
        const elapsed = time - at - instance * interval;
        if (elapsed < 0 || elapsed >= path.duration) continue;
        const current = path.steps.find(step => elapsed < step.until);
        if (!current) continue;
        const wait = current.kind === "WAIT_FOR_SECONDS";
        const remaining = current.until - elapsed;
        if (current.scope) messages.add(name + " · " + current.label + " " +
          (wait ? remaining.toFixed(1) : current.wait ?? "未知") + " 秒");
        if (current.cell && (path.connect || current.scope || ["START", "END", "APPEAR_AT_POS"].includes(current.kind))) {
          point(current.cell, wait ? "#ffd285" : color, wait ? 12 : 7,
            wait ? String(Math.ceil(remaining)) : "");
        }
      }
    }
    clock.textContent = time.toFixed(1) + " / " + duration.toFixed(1) + " 秒";
    waiting.textContent = [...messages].join("；") || (tracks.length ? "" : "没有可绑定的名义路线，请查原始条件或选择额外路线。");
  }
  function saveTime() {
    Object.assign(local, {group: group.value, enemy: enemy.value, route: route.value,
      speed: speed.value, time});
    persist();
  }
  function tick(now) {
    time = Math.min(duration, time + (last === undefined ? 0 : (now - last) / 1000) * Number(speed.value));
    last = now;
    scrub.value = String(time);
    draw();
    if (time >= duration) return pause();
    if (now - lastSaved > 250) { saveTime(); lastSaved = now; }
    frame = requestAnimationFrame(tick);
  }
  function pause(remember = true) {
    cancelAnimationFrame(frame);
    running = false;
    play.textContent = "播放";
    if (remember) saveTime();
  }
  function start() {
    if (time >= duration) time = 0;
    last = undefined;
    running = true;
    play.textContent = "暂停";
    frame = requestAnimationFrame(tick);
  }
  function selectTracks(restore) {
    const wanted = restore ? local.route : route.value;
    declarations = playback.spawns.filter(row =>
      row.group === group.value && (!enemy.value || row.enemies.includes(enemy.value)));
    const extra = group.value === "extra";
    const labels = declarations.map(row => {
      const names = row.enemies.map(key => enemies.get(key)?.name).join(" / ");
      const seq = row.queue.fragment ?? row.queue.phase;
      return [row.key, "第 " + seq + " 组 · " + (names || "未识别实体") +
        " ×" + row.original.count + (row.candidate ? " · 候选" : "") + " · 条目 " + (Number(row.key) + 1)];
    });
    options(route, extra ? playback.extra.map((_, i) => ["extra:" + i, "额外路线 " + (i + 1)]) :
      [["", "全部匹配条目"], ...labels]);
    set(route, wanted, extra ? "extra:0" : "");
    const displayed = declarations.filter(row => !route.value || row.key === route.value);
    const extraPath = extra ? playback.extra[Number(route.value.split(":")[1])] : null;
    tracks = extraPath ? [{path: extraPath, at: 0, interval: 0, count: 1, name: "额外路线"}] :
      displayed.filter(row => row.route !== null && playback.routes[row.route].duration > 0).map(row =>
        ({path: playback.routes[row.route], at: row.original.preDelay, interval: row.original.interval,
          count: row.original.count, name: row.enemies.map(key => enemies.get(key)?.name).join(" / ")}));
    duration = tracks.reduce((max, track) =>
      Math.max(max, track.at + Math.max(0, track.count - 1) * track.interval + track.path.duration), 0);
    time = restore ? Math.min(local.time ?? 0, duration) : 0;
    scrub.max = String(duration);
    scrub.value = String(time);
    play.disabled = scrub.disabled = duration === 0;
    readable.replaceChildren();
    for (const row of displayed) {
      const q = row.queue;
      const action = row.original;
      const timing = q.kind === "main"
        ? "波前 " + q.wave_pre_delay + " 秒 · 波后 " + q.wave_post_delay + " 秒 · 片段前 " +
          q.fragment_pre_delay + " 秒" + (q.wave_wait_limit >= 0 ? " · 下一波等待上限 " + q.wave_wait_limit + " 秒" : "")
        : "分支 " + q.branch + " · 本段前 " + q.phase_pre_delay + " 秒 · 触发与路线归属待确认";
      const keys = [action.hiddenGroup, action.randomSpawnGroupKey, action.randomSpawnGroupPackKey].filter(Boolean);
      add(readable, "p", timing + " · 条目延迟 " + action.preDelay + " 秒 · 间隔 " +
        action.interval + " 秒 · 配置数量 " + action.count + (keys.length ? " · 条件组 " + keys.join(" / ") : ""));
    }
    if (extraPath) add(readable, "p", "独立额外路线。实际触发来源待确认。");
    raw.textContent = JSON.stringify(extraPath?.original ??
      displayed.map(row => ({queue: row.queue, action: row.original, route: playback.routes[row.route]?.original})), null, 2);
    draw();
  }
  for (const control of [group, enemy, route]) control.onchange = () => {
    pause(false);
    selectTracks(false);
    saveTime();
  };
  scrub.oninput = () => { time = Number(scrub.value); draw(); saveTime(); };
  speed.onchange = saveTime;
  map.addEventListener("toggle", () => { if (!map.open && running) pause(); });
  selectTracks(true);

  const overview = add(root, "div");
  overview.className = "battle-section";
  add(overview, "h2", "敌人数值与机制");
  add(overview, "p", "生命、攻击、防御和法抗列显示已证环境分项，完整本局面板待确认。移速、重量与基础攻击间隔列为原配置。数量按固定声明 / 条件候选分列，同一候选组不可相加为实际出怪。").className = "battle-scope";
  const scroller = add(overview, "div");
  scroller.className = "battle-table-scroll";
  const table = add(scroller, "table");
  const head = add(add(table, "thead"), "tr");
  for (const label of ["敌人", "档次", "固定 / 候选", "生命", "攻击", "防御", "法抗", "移速", "重量", "基础间隔（秒）"]) {
    add(head, "th", label).scope = "col";
  }
  const records = add(table, "tbody");
  const entries = new Map();
  for (const item of page.enemies) {
    const row = add(records, "tr");
    row.id = "battle-enemy-" + item.key;
    const name = add(row, "th");
    name.scope = "row";
    const show = action(name, item.name + " · " + item.reference, () => {
      expanded.hidden = !expanded.hidden;
      local.open[key] = !expanded.hidden;
      show.setAttribute("aria-expanded", String(!expanded.hidden));
      persist();
    });
    row.onclick = event => { if (!show.contains(event.target)) show.click(); };
    if (item.image) {
      const icon = document.createElement("img");
      icon.src = asset(item.image);
      icon.alt = "";
      show.prepend(icon);
    }
    for (const cell of [item.tier, item.counts.join(" / "), ...item.stats, ...item.movement]) add(row, "td", cell);
    const key = "enemy:" + item.key;
    const expanded = add(records, "tr");
    expanded.hidden = !local.open[key];
    show.setAttribute("aria-expanded", String(!expanded.hidden));
    const body = add(expanded, "td");
    body.colSpan = head.children.length;
    add(body, "p", item.mechanics);
    if (item.pending.length) add(details(body, key + ":rules", "待核验修正与原始条件"), "p", item.pending.join("\n"));
    const spawns = details(body, key + ":spawns", "本关出怪记录（" + item.spawns.length + " 条）");
    for (const spawn of item.spawns) add(details(spawns, key + ":" + spawn.key, spawn.label), "p", spawn.text);
    if (!item.spawns.length) add(spawns, "p", "暂无直接出怪记录。");
    action(body, item.tier === "领袖" ? "查看专属首领机制" : "完整机制阅读器",
      () => api.request(item.tier === "领袖" ? "boss" : "native-enemy", item.key, () => {}));
    action(body, "在地图筛选此敌人", () => {
      enemy.value = item.key;
      enemy.onchange();
      map.open = true;
      map.scrollIntoView();
    });
    entries.set(item.key, {show, row, expanded});
  }

  const objects = details(root, "battle-objects", "装置与机关（" + page.objects.length + " 项）");
  if (!page.objects.length) add(objects, "p", "本关未列预置装置。");
  for (const [index, item] of page.objects.entries()) {
    const suffix = [item.hard ? "强化预置" : "", item.hidden ? "隐藏声明" : ""].filter(Boolean).join(" · ");
    add(details(objects, "object:" + index, item.name + (suffix ? " · " + suffix : "")), "p", item.text);
  }
  if (page.objects.length) action(objects, "装置与启用记录", () => api.activate("objects"));
  const original = details(root, "battle-original", "关卡说明与原始符文");
  add(original, "p", page.summary);
  add(original, "pre", JSON.stringify(page.runes, null, 2));

  const context = add(root, "footer");
  add(context, "h2", "本机预览参数");
  add(context, "p", "本局记录 · 分队 " + page.squad + "  ·  保密等级 " + gradeLabel + "  ·  " + page.zone);
  if (page.has_environment_stats) {
    const applied = page.grade === null ? "本局已读保密等级 " + gradeLabel : "模拟保密等级 " + page.grade;
    add(context, "p", "已核对的敌人环境分项采用" + applied + "。");
  } else {
    const selected = page.grade === null ? "本局已读保密等级 " + gradeLabel : "模拟保密等级 " + page.grade;
    add(context, "p", "当前选择 " + selected + "，暂无可核对的敌人环境分项。");
  }
  const relicGroups = [
    ["已计入敌人数值的生效藏品", page.applied_relics, "当前表格未带入敌方藏品。"],
    ["其他已读藏品", page.other_relics, "暂无其他已读藏品。"],
  ];
  for (const [title, items, empty] of relicGroups) {
    add(context, "h3", title);
    if (!items.length) {
      add(context, "p", empty);
      continue;
    }
    const icons = add(context, "div");
    icons.className = "battle-relics";
    for (const item of items) {
      const figure = add(icons, "figure");
      if (item.usage) figure.title = item.usage;
      if (item.image) {
        const icon = add(figure, "img");
        icon.src = asset(item.image);
        icon.alt = "";
      }
      add(figure, "figcaption", item.name);
      if (item.attributes) add(figure, "small", "计入" + item.attributes.join("、"));
    }
  }
  add(context, "p", page.include_enemy_relics
    ? "其他藏品仅展示说明 · 作用于我方、需局内条件或叠加待确认，未计入上表数值。"
    : "当前为难度基准对照。所有藏品均未计入上表数值。").className = "battle-scope";
  const describedRelics = relicGroups.flatMap(([, items]) => items).filter(item => item.usage);
  if (describedRelics.length) {
    const descriptions = details(context, "battle-relic-descriptions", "查阅固定藏品说明");
    for (const item of describedRelics) add(descriptions, "p", item.name + " · " + item.usage);
  }
  add(context, "p", "生效列表表示至少一名敌人适用，只计入标出的属性。其余属性和分队增益仅供查阅。").className = "battle-scope";
  if (page.focus && page.focusSerial !== local.focusSerial && entries.has(page.focus)) {
    const {row, show, expanded} = entries.get(page.focus);
    if (expanded.hidden) show.click();
    local.focusSerial = page.focusSerial;
    requestAnimationFrame(() => { row.scrollIntoView({block: "start"}); persist(); });
  }
  return () => pause(false);
};
