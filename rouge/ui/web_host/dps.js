"use strict";

window.rougeReaders.dps = (main, payload, saved, api) => {
  const {element} = api;
  const page = element(main, "div");
  page.className = "dps-page";
  const defaults = {
    operator: "", skill: null, level: null, rank: null, rank_reference: "",
    apply_run_settings: true, stage: "", enemy: "", orb_mode: "unknown",
    defense: 0, resistance: 0, continuous_attacks: true, elapsed: 0,
    window_seconds: null, healing_targets: 1, options: {},
  };
  const sameRun = saved.epoch === payload.epoch;
  const state = sameRun ? {...saved} : {};
  state.epoch = payload.epoch;
  state.inputs = {...defaults, ...state.inputs};
  state.open = state.open || {};
  const inputs = state.inputs;
  const recruited = new Set(payload.recruited);
  const operators = new Map(payload.operators.map(row => [row.id, row]));
  const professions = [
    ["recruited", `已招募（${recruited.size}）`],
    ...Object.entries(payload.professions),
    ["all", "全部职业"],
  ];
  state.profession = professions.some(([key]) => key === state.profession) ? state.profession : "recruited";
  const persist = () => api.remember(state);
  const clearTraining = () => {
    Object.assign(inputs, {skill:null, level:null, rank:null, rank_reference:"", options:{}});
  };
  const chooseOperator = identity => {
    if (identity !== inputs.operator) clearTraining();
    inputs.operator = identity;
  };
  if (payload.selection_request && saved.selection !== payload.selection_request) {
    chooseOperator(payload.selected_operator);
    state.profession = recruited.has(inputs.operator) ? "recruited" :
      (operators.get(inputs.operator)?.profession || "all");
  }
  state.selection = payload.selection_request;
  if (!operators.has(inputs.operator) ||
      (state.profession === "recruited" && !recruited.has(inputs.operator))) {
    chooseOperator(state.profession === "recruited" ? payload.recruited[0] || "" : "");
  }
  if (inputs.stage && inputs.stage !== "manual" &&
      !payload.stages.some(row => row.id === inputs.stage)) inputs.stage = "";
  if (state.targetStage !== (inputs.stage || payload.current_stage) ||
      (!inputs.stage && state.currentIdentity !== payload.current_identity)) {
    inputs.enemy = "";
    inputs.orb_mode = "unknown";
  }
  state.targetStage = inputs.stage || payload.current_stage;
  state.currentIdentity = payload.current_identity;

  const summary = element(page, "div");
  summary.className = "dps-summary";
  summary.id = "dps-result";
  const heading = element(summary, "div");
  heading.className = "dps-heading";
  const photo = element(heading, "img");
  photo.hidden = true;
  photo.alt = "";
  const title = element(heading, "h1", "干员伤害计算");
  const status = element(summary, "p", "正在读取计算条件…");
  status.id = "dps-status";
  status.setAttribute("role", "status");
  const numbers = element(summary, "div");
  numbers.className = "dps-numbers";
  const relics = element(summary, "div");
  relics.className = "dps-relics";
  const fields = element(page, "div");
  fields.className = "dps-selectors";

  function field(parent, text, id, type) {
    const label = element(parent, "label");
    element(label, "span", text);
    const control = element(label, type === "select" ? "select" : "input");
    control.id = `dps-${id}`;
    if (type !== "select") control.type = type;
    return control;
  }

  function option(parent, value, label) {
    const row = element(parent, "option", label);
    row.value = value;
    return row;
  }

  function choices(control, rows, selected) {
    control.replaceChildren();
    for (const [value, text] of rows) option(control, value, text);
    control.value = selected ?? "";
  }

  function numberField(parent, label, id, minimum, maximum, step) {
    const control = field(parent, label, id, "number");
    Object.assign(control, {min: minimum, max: maximum, step});
    return control;
  }

  function fold(parent, key, label) {
    const box = element(parent, "details");
    box.dataset.key = `dps-${key}`;
    box.open = !!state.open[key];
    element(box, "summary", label);
    box.ontoggle = () => {
      state.open[key] = box.open;
      persist();
    };
    return box;
  }

  const profession = field(fields, "职业", "profession", "select");
  choices(profession, professions, state.profession);
  const operator = field(fields, "干员", "operator", "select");
  const skill = field(fields, "技能", "skill", "select");
  const scope = field(fields, "计算方式", "scope", "select");
  choices(scope, [["run", "套用本局分队与难度"], ["archive", "纯档案预览"]],
          inputs.apply_run_settings ? "run" : "archive");
  const environment = element(page, "p");
  environment.className = "dps-muted dps-environment";
  const cultivation = fold(page, "training", "培养和技能等级");
  const training = element(cultivation, "div");
  training.className = "dps-input-grid";
  const level = numberField(training, "等级", "level", 1, 90, 1);
  const rank = field(training, "技能等级", "rank", "select");
  const rankSource = field(training, "技能等级参考", "rank-source", "select");
  const restore = element(cultivation, "button", "恢复已读培养与技能");
  restore.type = "button";
  restore.id = "dps-restore-training";
  const trainingNotes = element(cultivation, "div");
  trainingNotes.className = "dps-training";

  const conditions = fold(page, "conditions", "目标与计算条件");
  const targetFields = element(conditions, "div");
  targetFields.className = "dps-input-grid";
  const stage = field(targetFields, "目标关卡", "stage", "select");
  option(stage, "", payload.current_name ? `跟随本局 · ${payload.current_name}` : "跟随本局 · 暂无确认关卡");
  option(stage, "manual", "手动目标（自定义防御和法抗）");
  for (const group of new Set(payload.stages.map(row => row.group))) {
    const groupNode = element(stage, "optgroup");
    groupNode.label = group;
    for (const row of payload.stages.filter(row => row.group === group)) option(groupNode, row.id, row.name);
  }
  stage.value = inputs.stage;
  const enemy = field(targetFields, "候选敌人", "enemy", "select");
  const orb = field(targetFields, "源阶方行动情景", "orb-mode", "select");
  choices(orb, [
    ["unknown", "阶段及来源列待核对"],
    ["active_same_column", "全程行动 · 来源均在占据列内"],
    ["active_other_column", "全程行动 · 来源均在占据列外"],
  ], inputs.orb_mode);
  const defense = numberField(targetFields, "手动防御", "defense", 0, 100000, 1);
  const resistance = numberField(targetFields, "手动法抗（%）", "resistance", 0, 100, 0.1);
  const interval = numberField(targetFields, "观察窗口（秒，留空按技能）", "window-seconds", 0, 3600, 0.01);
  const elapsed = numberField(targetFields, "技能开始前在场时间（秒）", "elapsed", 0, 3600, 0.01);
  const attacks = field(targetFields, "持续普攻回技力", "continuous-attacks", "checkbox");
  const healing = numberField(targetFields, "满额受疗目标数", "healing-targets", 0, 100, 1);
  const extraFields = element(conditions, "div");
  extraFields.className = "dps-input-grid";
  const report = element(page, "div");
  report.className = "dps-report";
  for (const [control, value] of [[defense, inputs.defense], [resistance, inputs.resistance],
    [interval, inputs.window_seconds], [elapsed, inputs.elapsed], [healing, inputs.healing_targets]]) {
    control.value = value ?? "";
  }
  attacks.checked = inputs.continuous_attacks;

  function filteredOperators() {
    if (state.profession === "recruited") return payload.operators.filter(row => recruited.has(row.id));
    return payload.operators.filter(row => state.profession === "all" || row.profession === state.profession);
  }

  function listOperators() {
    const rows = filteredOperators();
    const empty = state.profession === "recruited" && !rows.length ?
      "暂无已招募干员 · 可切换职业" : "选择干员";
    choices(operator, [["", empty], ...rows.map(row => [row.id, row.name])], inputs.operator);
  }
  listOperators();
  let requestNumber = 0;
  let firstResult = true;
  let applyingResult = false;
  function rememberScroll() {
    if (firstResult || applyingResult) return;
    state.scroll = window.scrollY;
    persist();
  }
  window.addEventListener("scroll", rememberScroll);
  const displayNumber = new Intl.NumberFormat("zh-CN", {maximumFractionDigits:2});
  function formatted(value, unit, range) {
    if (range) return `${displayNumber.format(range.lower)}–${displayNumber.format(range.upper)}${unit}`;
    if (value == null) return "未知";
    return (typeof value === "number" ? displayNumber.format(value) : String(value)) + unit;
  }

  function metric(parent, label, value, unit = "", range = null, major = false) {
    const box = element(parent, "div");
    box.className = major ? "dps-metric dps-major" : "dps-metric";
    element(box, "small", label);
    element(box, "strong", formatted(value, unit, range));
  }

  function showReport(result) {
    const {skill: model, stats} = result;
    summary.dataset.complete = String(result.complete);
    status.textContent = (result.complete ? "支持范围内的估算" : "估算不完整 · 展开查看待确认项") +
      (result.specified_window ? ` · 观察窗口 ${formatted(result.requested_window, " 秒")} · 已计 ${formatted(model.window_seconds, " 秒")}` : "");
    for (const [kind, label, rate] of [["damage", "伤害", "dps"], ["healing", "治疗", "hps"]]) {
      if (kind === "damage" && !result.has_damage && result.has_healing) continue;
      if (kind === "healing" && !result.has_healing && result.has_damage) continue;
      const totalKey = (result.specified_window ? "window_" : "total_") + kind;
      const rateKey = (result.specified_window ? "window_" : "cycle_") + rate;
      metric(numbers, `${result.specified_window ? "窗口" : "单次技能"}总${label}`, model[totalKey], "",
             model[totalKey + "_range"], true);
      metric(numbers, `${result.specified_window ? "窗口平均" : "周期平均"}每秒${label}`, model[rateKey], "",
             model[rateKey + "_range"], true);
    }
    for (const [label, key, unit] of [["预计生命", "hp", ""], ["预计攻击", "attack", ""],
      ["预计防御", "defense", ""], ["预计法抗", "resistance", "%"], ["预计攻速", "attack_speed", " 点"]]) {
      metric(numbers, label, stats[key], unit);
    }
    metric(numbers, "技能消耗", model.sp_cost, " 技力");
    for (const [label, key] of [["初动", "initial_seconds"], ["充能", "recharge_seconds"], ["回转", "cycle_seconds"]]) {
      metric(numbers, label, model[key], " 秒", model[key + "_range"]);
    }
    if (result.relics.length) {
      element(relics, "span", "已计藏品");
      for (const row of result.relics) {
        const item = element(relics, "div");
        item.title = row.name;
        if (row.image) {
          const thumbnail = element(item, "img");
          thumbnail.alt = "";
          thumbnail.src = "rouge://asset/" + row.image;
        }
        element(item, "small", row.name);
      }
    } else element(relics, "span", "当前没有已计入的藏品效果");
    const notes = fold(report, "limits", "估算范围与待确认项");
    element(notes, "p", result.scope);
    for (const line of new Set([...result.warnings, ...result.notes])) element(notes, "p", line);
    for (const section of result.sections) {
      const block = fold(report, "report-" + section.id, section.title);
      if (section.metrics.length) {
        const table = element(block, "dl");
        table.className = "dps-detail-metrics";
        for (const row of section.metrics) {
          element(table, "dt", row.label);
          element(table, "dd", formatted(row.value, row.unit ? " " + row.unit : "", row.range));
        }
      }
      for (const line of section.notes) element(block, "p", line);
    }
    const tech = fold(report, "technical", "计算报告与技术资料");
    const technical = fold(tech, "raw", "原始报告");
    element(tech, "p", result.text);
    element(technical, "p", result.technical);
  }

  function syncForm(data) {
    title.textContent = data.name ? data.name + " · 干员伤害计算" : "干员伤害计算";
    photo.hidden = !data.portrait;
    if (data.portrait) photo.src = "rouge://asset/" + data.portrait;
    else photo.removeAttribute("src");
    choices(skill, (data.skills || []).map(row => [row.id, row.name]), data.skill);
    skill.disabled = !data.skills?.length;
    skill.title = data.skills?.find(row => row.id === data.skill)?.name || "";
    const pickedSkill = data.skills?.find(row => row.id === data.skill);
    skillPicture.hidden = !pickedSkill?.image;
    if (pickedSkill?.image) skillPicture.src = "rouge://asset/" + pickedSkill.image;
    else skillPicture.removeAttribute("src");
    level.value = data.level ?? "";
    if (inputs.level != null) inputs.level = data.level ?? null;
    level.max = data.level_max ?? 90;
    level.disabled = data.level == null;
    choices(rank, Array.from({length: data.rank_max || 0}, (_, i) =>
      [i+1, i < 7 ? `等级 ${i + 1}` : `专精 ${i - 6}`]), data.rank);
    rank.disabled = data.rank == null;
    if (inputs.rank != null) inputs.rank = data.rank ?? null;
    const references = [["", data.rank_source || "按已读值或档案"]];
    if (data.account_rank != null) references.push(["account", `账号已读参考 · 等级 ${data.account_rank}`]);
    if (data.common_rank != null) references.push(["common", `本局公共等级参考 · 等级 ${data.common_rank}`]);
    if (!references.some(([key]) => key === inputs.rank_reference)) inputs.rank_reference = "";
    choices(rankSource, references, inputs.rank_reference);
    rankSource.disabled = references.length < 2;
    restore.disabled = data.level == null;
    trainingNotes.replaceChildren();
    for (const row of data.training || []) {
      element(trainingNotes, "p", `${row.label} ${row.value ?? "未确认"}${row.source ? " · " + row.source : ""}`);
    }
    if (data.rank_override) element(trainingNotes, "p", "技能等级已按页内模拟调整。");
    if (data.training_notice) element(trainingNotes, "p", data.training_notice);
    if (data.environment) {
      const env = data.environment;
      environment.textContent = `本局已读 · ${env.squad || "分队待确认"} · 保密等级 ${env.grade ?? "待确认"} · ${env.zone || "区域待确认"}` +
        (inputs.apply_run_settings ? "" : "。档案预览仍使用当前培养、持有藏品与目标。");
    }
    choices(enemy, [["", "手动目标 · 防御与法抗"],
      ...(data.targets || []).map(row => [row.key, row.name])], data.target_enemy);
    inputs.enemy = data.target_enemy || "";
    enemy.disabled = !data.targets?.length;
    orb.closest("label").hidden = !data.source_orb;
    defense.disabled = resistance.disabled = !!inputs.enemy;
    healing.closest("label").hidden = data.healing_max == null;
    healing.max = data.healing_max ?? 100;
    healing.value = data.healing_targets ?? inputs.healing_targets;
    extraFields.replaceChildren();
    for (const row of data.options || []) {
      const id = "option-" + row.key;
      const control = row.kind === "checkbox" ? field(extraFields, row.label, id, "checkbox") :
        numberField(extraFields, row.label, id, row.minimum, row.maximum, row.kind === "integer" ? 1 : "any");
      if (row.kind === "checkbox") control.checked = row.value;
      else control.value = row.value ?? "";
      if (row.key in inputs.options) inputs.options[row.key] = row.value;
      control.onchange = () => {
        if (!control.reportValidity()) return;
        inputs.options[row.key] = row.kind === "checkbox" ? control.checked :
          (control.value || !row.optional ? Number(control.value) : null);
        calculate();
      };
    }
  }

  const skillPicture = element(skill.closest("label"), "img");
  skillPicture.className = "dps-skill-icon";
  skillPicture.alt = "";
  skillPicture.hidden = true;
  function calculate() {
    const requested = ++requestNumber;
    const readingPosition = firstResult ? state.scroll || 0 : window.scrollY;
    persist();
    applyingResult = true;
    delete summary.dataset.complete;
    numbers.replaceChildren();
    relics.replaceChildren();
    report.replaceChildren();
    status.textContent = "正在计算…";
    api.request("calculate", inputs, data => {
      if (!data || requested !== requestNumber) return;
      if ("operator" in data) syncForm(data);
      if (data.result) showReport(data.result);
      else status.textContent = data.message || "当前计算暂不可用。";
      window.scrollTo(0, readingPosition);
      firstResult = false;
      applyingResult = false;
      persist();
    });
  }

  profession.onchange = () => {
    state.profession = profession.value;
    const rows = filteredOperators();
    if (!rows.some(row => row.id === inputs.operator)) chooseOperator(rows[0]?.id || "");
    listOperators();
    calculate();
  };
  operator.onchange = () => { chooseOperator(operator.value); calculate(); };
  skill.onchange = () => {
    inputs.skill = Number(skill.value);
    inputs.rank = null;
    inputs.rank_reference = "";
    inputs.options = {};
    calculate();
  };
  scope.onchange = () => { inputs.apply_run_settings = scope.value === "run"; calculate(); };
  stage.onchange = () => {
    inputs.stage = stage.value;
    state.targetStage = inputs.stage || payload.current_stage;
    inputs.enemy = "";
    inputs.orb_mode = "unknown";
    calculate();
  };
  enemy.onchange = () => { inputs.enemy = enemy.value; inputs.orb_mode = "unknown"; orb.value = "unknown"; calculate(); };
  orb.onchange = () => { inputs.orb_mode = orb.value; calculate(); };
  rankSource.onchange = () => { inputs.rank_reference = rankSource.value; inputs.rank = null; calculate(); };
  rank.onchange = () => { inputs.rank = Number(rank.value); calculate(); };
  restore.onclick = () => { clearTraining(); calculate(); };
  attacks.onchange = () => { inputs.continuous_attacks = attacks.checked; calculate(); };
  for (const [control, key, empty] of [[level, "level", null], [interval, "window_seconds", null],
    [defense, "defense", 0], [resistance, "resistance", 0], [elapsed, "elapsed", 0], [healing, "healing_targets", 1]]) {
    control.onchange = () => {
      if (!control.reportValidity()) return;
      inputs[key] = control.value ? Number(control.value) : empty;
      calculate();
    };
  }
  if (payload.archive_notice) {
    const source = fold(page, "sources", "资料和数值版本");
    element(source, "p", payload.archive_notice);
  }
  calculate();
  return () => {
    requestNumber += 1;
    window.removeEventListener("scroll", rememberScroll);
  };
};
