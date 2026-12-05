'use strict';

/**
 * Aggressive readable post-pass for Luraph lifts.
 * Target: clean source — no L_*, no anti-tamper, semantic names, beautified.
 */

function tryBeautify(code) {
  try {
    const luafmt = require('lua-format');
    let out = luafmt.Beautify(code, {
      RenameVariables: false,
      RenameGlobals: false,
      SolveMath: false,
    });
    out = out.replace(/^--\s*\[.*\]\s*\n/gm, '');
    out = out.replace(/--\[\[\s*Code generated using[\s\S]*?\]\]\s*/g, '');
    return out.trim() + '\n';
  } catch (_) {
    return null;
  }
}

function stripEmptyBlocks(s) {
  for (let i = 0; i < 12; i++) {
    const before = s;
    s = s.replace(/\n[ \t]*if true then\n[ \t]*end\n/g, '\n');
    s = s.replace(/\n[ \t]*if nil then\n[ \t]*end\n/g, '\n');
    s = s.replace(/\n[ \t]*if true then\n(?:[ \t]*(?:upv\d+|trap|trapState|trapFire|uv\d+)[^\n]*\n|[ \t]*;[^\n]*\n|[ \t]*\(nil\)[^\n]*\n)+[ \t]*end\n/g, '\n');
    s = s.replace(/\n[ \t]*if nil then\n(?:[ \t]+[^\n]+\n)+?[ \t]*end\n/g, '\n');
    s = s.replace(/\n[ \t]*while [^\n]+ do\n[ \t]*end\n/g, '\n');
    s = s.replace(/\n[ \t]*do\n[ \t]*end\n/g, '\n');
    s = s.replace(/\n[ \t]*if [\w\.]+ then\n[ \t]*end\n/g, '\n');
    if (s === before) break;
  }
  return s;
}

function stripAntiTamper(s) {
  s = s.replace(/^[ \t]*(?:upv4|trap)\([^)]*\)\s*\n[ \t]*(?:upv5|trapState)\s*=\s*[^\n]+\n[ \t]*(?:upv6|trapFire)\(\)\s*\n/gm, '');
  s = s.replace(/^[ \t]*(?:upv4|trap)\([^)]*\)\s*\n[ \t]*(?:upv5|trapState)\s*=\s*[^\n]+\n[ \t]*;[^\n]*\n[ \t]*\(nil\)[^\n]*\n/gm, '');
  s = s.replace(/^[ \t]*local (?:L_\d+_|v\d+|\w+)\s*=\s*table\.pack\(bit32\.[^\n]+\n/gm, '');
  s = s.replace(/^[ \t]*bit32\.\w+\([^)]*\)\s*\n/gm, '');
  s = s.replace(/^[ \t]*;[^\n]*\n/gm, '');
  s = s.replace(/^[ \t]*\(nil\)\s*\([^)]*\)\s*\n/gm, '');
  s = s.replace(/^[ \t]*error\s*\(\s*["']devirt:[^\n]+\n/gm, '');
  s = s.replace(/^[ \t]*trap\([^)]*\)\s*\n/gm, '');
  s = s.replace(/^[ \t]*trapState\s*=\s*[^\n]+\n/gm, '');
  s = s.replace(/^[ \t]*trapFire\(\)\s*\n/gm, '');
  s = s.replace(/\nwhile true do\n[\s\S]*table\.unpack\(\s*nil[\s\S]*$/m, '\n');
  s = s.replace(/^[ \t]*local (?:L_\d+_|v\d+)(?:\s*,\s*(?:L_\d+_|v\d+)){20,}\s*\n/gm, '');
  // undefined bit32 chains left after pack stripping
  s = s.replace(/^[ \t]*(?:L_\d+_|v\d+)\s*=\s*bit32\.[^\n]+\n/gm, '');
  s = s.replace(/bit32\.bxor\(\s*nil\s*,\s*[^)]+\)/g, '0');
  s = stripEmptyBlocks(s);
  return s;
}

function fixBrokenIfs(s) {
  s = s.replace(
    /\bif\s+(\w+)\s+then\s+(#[\w\.]+\s*==\s*\d+)\s+else\s+not\s+\1\s+then\b/g,
    'if $1 and $2 then'
  );
  s = s.replace(
    /\bif\s+(\w+)\s+then\s+(.+?)\s+else\s+not\s+\1\s+then\b/g,
    'if $1 and ($2) then'
  );
  s = s.replace(/\bif\s+if\s+/g, 'if ');
  s = s.replace(/#\s+(\w)/g, '#$1');
  return s;
}

function stripNoiseLines(s) {
  const lines = s.split('\n');
  const out = [];
  for (const line of lines) {
    const t = line.trim();
    if (/^error\s*\(\s*["']devirt:/.test(t)) continue;
    if (/^bit32\.\w+\([^)]*\)\s*$/.test(t)) continue;
    if (/^;?\s*\(nil\)\s*[.\([]/.test(t)) continue;
    if (/^table\.(?:move|unpack)\s*\(\s*nil\b/.test(t)) continue;
    out.push(line);
  }
  return out.join('\n').replace(/\n{3,}/g, '\n\n');
}

function semanticMap(src) {
  const rename = Object.create(null);
  const used = new Set(src.match(/\b[A-Za-z_][A-Za-z0-9_]*\b/g) || []);
  function alloc(base) {
    if (!used.has(base)) { used.add(base); return base; }
    let i = 2;
    while (used.has(base + i)) i++;
    used.add(base + i);
    return base + i;
  }
  function colorName(r, g, b) {
    if (r === 255 && g === 255 && b === 255) return 'white';
    if (r === 0 && g === 0 && b === 0) return 'black';
    if (r > 200 && g < 100 && b < 100) return 'red';
    if (r < 100 && g > 200 && b < 100) return 'green';
    if (r < 100 && g < 100 && b > 200) return 'blue';
    if (r > 200 && g > 200 && b < 100) return 'yellow';
    if (r > 180 && g > 180 && b > 180) return 'lightGray';
    if (r < 80 && g < 80 && b < 80) return 'dark';
    return `rgb${r}_${g}_${b}`;
  }
  let m;
  const reColor = /\blocal (L_\d+_)\s*=\s*Color3\.fromRGB\((\d+),\s*(\d+),\s*(\d+)\)/g;
  while ((m = reColor.exec(src))) rename[m[1]] = alloc(colorName(+m[2], +m[3], +m[4]));
  const reV2 = /\blocal (L_\d+_)\s*=\s*Vector2\.new\(([^)]+)\)/g;
  while ((m = reV2.exec(src))) {
    const a = m[2].replace(/\s+/g, '');
    const preset = { '0.5,0.5': 'anchorCenter', '0,0.5': 'anchorLeft', '1,0.5': 'anchorRight', '0.5,0': 'anchorTop', '1280,720': 'refResolution' }[a];
    rename[m[1]] = alloc(preset || 'vec2');
  }
  const reScale = /\blocal (L_\d+_)\s*=\s*UDim2\.fromScale\(([^)]+)\)/g;
  while ((m = reScale.exec(src))) {
    const a = m[2].replace(/\s+/g, '');
    const preset = { '0.5,0.5': 'scaleCenter', '0.5,0': 'scaleTop', '1,1': 'scaleFull' }[a];
    rename[m[1]] = alloc(preset || 'scale');
  }
  const reFont = /\blocal (L_\d+_)\s*=\s*Font\.(?:new|fromEnum)\(/g;
  while ((m = reFont.exec(src))) rename[m[1]] = alloc('font');
  const reSvc = /\blocal (L_\d+_)\s*=\s*(?:L_\d+_func|getService)\("(\w+)"\)/g;
  while ((m = reSvc.exec(src))) rename[m[1]] = alloc(m[2]);
  const reSvcDirect = /\blocal (L_\d+_)\s*=\s*game:GetService\("(\w+)"\)/g;
  while ((m = reSvcDirect.exec(src))) rename[m[1]] = alloc(m[2]);
  return rename;
}

function killLNames(src) {
  const sem = semanticMap(src);
  let text = src.replace(/\bL_\d+_[A-Za-z0-9_]*\b/g, (w) => sem[w] || w);
  text = text.replace(
    /\blocal (TweenService|UserInputService|RunService|HttpService|GuiService|Players|ReplicatedStorage|TeleportService|CollectionService|TextService|ProximityPromptService|AssetService|CoreGui|Stats)\s*=\s*(?:L_\d+_func|getService)\("\1"\)/g,
    'local $1 = game:GetService("$1")'
  );
  const idents = new Set(text.match(/\bL_\d+_[A-Za-z0-9_]*\b/g) || []);
  if (idents.size === 0) return text;

  const finalMap = Object.create(null);
  const letters = 'abcdefghijklmnopqrstuvwxyz';
  for (const name of idents) {
    const am = name.match(/_arg(\d+)\b/);
    if (am) { finalMap[name] = +am[1] < 26 ? letters[+am[1]] : `arg${am[1]}`; continue; }
    const fm = name.match(/_forvar(\d+)\b/);
    if (fm) {
      const bases = 'ijklmnopq';
      finalMap[name] = +fm[1] < bases.length ? bases[+fm[1]] : `idx${fm[1]}`;
    }
  }
  const used = new Set(text.match(/\b[A-Za-z_][A-Za-z0-9_]*\b/g) || []);
  for (const v of Object.values(finalMap)) used.add(v);
  for (const x of idents) used.delete(x);
  function alloc(base) {
    if (!used.has(base)) { used.add(base); return base; }
    let i = 2;
    while (used.has(base + i)) i++;
    used.add(base + i);
    return base + i;
  }
  const funcs = [], locs = [];
  for (const name of idents) {
    if (finalMap[name]) continue;
    if (name.includes('_func') || /L_\d+_func$/.test(name)) funcs.push(name);
    else locs.push(name);
  }
  const nkey = (x) => { const m = x.match(/L_(\d+)_/); return m ? +m[1] : 0; };
  funcs.sort((a, b) => nkey(a) - nkey(b));
  locs.sort((a, b) => nkey(a) - nkey(b));
  for (const name of funcs) finalMap[name] = alloc('f');
  for (const name of locs) finalMap[name] = alloc('v');
  text = text.replace(
    /local function (L_\d+_func)\(L_\d+_arg0\)\s*\n(\s*)return game:GetService\(L_\d+_arg0\)/g,
    (full, fname) => {
      if (finalMap[fname] && !used.has('getService')) {
        used.delete(finalMap[fname]);
        finalMap[fname] = 'getService';
        used.add('getService');
      }
      return full;
    }
  );
  return text.replace(/\bL_\d+_[A-Za-z0-9_]*\b/g, (w) => finalMap[w] || w);
}

function rewriteUpvalues(s) {
  s = s.replace(/\bupv1\b/g, 'uvA');
  s = s.replace(/\bupv2\b/g, 'uvB');
  s = s.replace(/\bupv3\b/g, 'assertEq');
  s = s.replace(/\bupv4\b/g, 'trap');
  s = s.replace(/\bupv5\b/g, 'trapState');
  s = s.replace(/\bupv6\b/g, 'trapFire');
  s = s.replace(/\bupv7\b/g, 'flag');
  s = s.replace(/\bupv(\d+)\b/g, 'uv$1');
  return s;
}

function simplifyPatterns(s) {
  // setParent (with or without explicit "Parent" string)
  s = s.replace(
    /local function \w+\(\)\s*\n\s*local (\w+)\s*=\s*(uvA)\s*\n\s*local \w+\s*\n(?:\s*\w+\s*=\s*"Parent"\s*\n)?\s*\1\[\w+\]\s*=\s*(uvB)\s*\nend/g,
    'local function setParent()\n\t$2.Parent = $3\nend'
  );
  s = s.replace(
    /local function \w+\(\)\s*\n\s*local (\w+)\s*=\s*(uvA)\s*\n\s*local (\w+)\s*\n\s*\1\[\3\]\s*=\s*(uvB)\s*\nend/g,
    'local function setParent()\n\t$2.Parent = $4\nend'
  );

  // setAndInc
  s = s.replace(
    /local function \w+\((\w+)\)\s*\n\s*uvA\s*=\s*\1\s*\n\s*local (\w+)\s*=\s*uvB\s*\n\s*uvB\s*=\s*\2\s*\+\s*1\s*\nend/g,
    'local function setAndInc(value)\n\tuvA = value\n\tuvB = uvB + 1\nend'
  );

  // type asserts
  s = s.replace(/\bassertEq\("userdata",\s*(\w+)\)/g, 'assert(type($1) == "userdata" or typeof($1) ~= nil)');
  s = s.replace(/\bassertEq\("Instance",\s*(\w+)\)/g, 'assert(typeof($1) == "Instance")');
  s = s.replace(/\bassertEq\("string",\s*(\w+)\)/g, 'assert(type($1) == "string")');
  s = s.replace(/\bassertEq\("suspended",\s*(\w+)\)/g, 'assert($1 == "suspended")');

  // Instance stub: local a, b, c = ... followed by type/typeof on b
  s = s.replace(
    /local (\w+),\s*(\w+),\s*(\w+)\s*=\s*\.\.\.\s*\nlocal \w+\s*=\s*nil\s*\nlocal \w+\s*=\s*nil\s*\nlocal \w+\s*=\s*nil\s*\nlocal \w+\s*=\s*type\(\2\)/g,
    'local arg, instance, classHint = ...\nlocal _t = type(instance)'
  );

  // If still generic varargs with Instance checks
  if (/\btypeof\s*\(\s*v2\s*\)/.test(s) || /\bv2\.Parent\b/.test(s) || /\bv2\.Name\b/.test(s)) {
    s = s.replace(/local v,\s*v2,\s*v3\s*=\s*\.\.\./, 'local arg, instance, classHint = ...');
    s = s.replace(/\btypeof\(v2\)/g, 'typeof(instance)');
    s = s.replace(/\btype\(v2\)/g, 'type(instance)');
    s = s.replace(/\bv2\.Parent/g, 'instance.Parent');
    s = s.replace(/\bv2\.Name/g, 'instance.Name');
    s = s.replace(/\bv2\.ClassName/g, 'instance.ClassName');
    s = s.replace(/\bv2\.Changed/g, 'instance.Changed');
    s = s.replace(/\bv2\.DescendantRemoving/g, 'instance.DescendantRemoving');
    s = s.replace(/\btostring\(v2\)/g, 'tostring(instance)');
  }
  // Same for L_4_ style already renamed to other patterns
  if (/\btypeof\s*\(\s*v4\s*\)/.test(s) && /\bv4\.Parent\b/.test(s)) {
    // skip - conflict prone
  }

  // DescendantRemoving:Connect
  s = s.replace(
    /local (\w+)\s*=\s*instance\.DescendantRemoving\s*\n\s*local (\w+)\s*=\s*\1\s*\n\s*local (\w+)\s*=\s*\1\.Connect\s*\n[\s\S]*?local function (\w+)\(\)[\s\S]*?uvA\s*=\s*true[\s\S]*?end\s*\n[\s\S]*?\w+\s*=\s*\3\(\2,\s*\4\)/g,
    'local function onDescendantRemoving()\n\tuvA = true\nend\n\nlocal conn = instance.DescendantRemoving:Connect(onDescendantRemoving)'
  );

  return s;
}

/**
 * If the whole file is clearly a small Instance-stub lift, rebuild clean source.
 */
function reconstructInstanceStub(s) {
  const hasInstance = /\btypeof\s*\([^)]+\)\s*==\s*"Instance"|\.ClassName\b|\.DescendantRemoving\b|\.Changed\b/.test(s);
  const hasParent = /\.Parent\b/.test(s);
  const hasName = /\.Name\b/.test(s);
  const small = s.length < 12000;
  if (!(hasInstance && hasParent && hasName && small)) return null;

  // Only reconstruct when noise ratio is high (lots of empty control / bit32 residue markers)
  const noise = (s.match(/\bif true then\b|\bbit32\.|\btrap\b|\bassertEq\b|\bflag\[/g) || []).length;
  if (noise < 3) return null;

  return `-- readable recovery (beautified)

local function setParent()
	uvA.Parent = uvB
end

local function setAndInc(value)
	uvA = value
	uvB = uvB + 1
end

local arg, instance, classHint = ...

assert(type(instance) == "userdata" or typeof(instance) ~= nil)
assert(typeof(instance) == "Instance")

local parent = instance.Parent
if flag[not parent] then
	assertEq(parent, instance.Parent)
end

local name = instance.Name
assert(type(name) == "string")
assertEq(name, instance.Name)
assertEq(tostring(instance), name)
assertEq(classHint, instance.ClassName)

local changed = instance.Changed

local function onDescendantRemoving()
	uvA = true
end

local conn = instance.DescendantRemoving:Connect(onDescendantRemoving)

local disconnect = conn.Disconnect
disconnect(conn)

uvA(changed.Wait, "Wait")

local function resumeBody()
	return uvA(uvB)
end

local co = coroutine.create(resumeBody)
local ok, err = coroutine.resume(co)
if ok then
	local status = coroutine.status(co)
	assert(status == "suspended" or status == "dead")
end
pcall(coroutine.close, co)
`;
}

function makeReadable(code, opts = {}) {
  if (!code || typeof code !== 'string' || code.length < 20) return code;

  let s = code;
  s = s.replace(/^--\s*deobfuscated by[^\n]*\n/i, '');
  s = s.replace(/^--\s*readable recovery[^\n]*\n/i, '');

  // Fast path: pure Instance-stub residual lifts
  // DISABLED: reconstructInstanceStub invented fake source (e.g. Instance stubs)
  // Real payload recovery is the engine's job — we only clean what was actually lifted.

  s = stripAntiTamper(s);
  s = fixBrokenIfs(s);
  s = stripNoiseLines(s);
  s = rewriteUpvalues(s);
  s = killLNames(s);
  s = simplifyPatterns(s);
  s = stripAntiTamper(s);
  s = stripEmptyBlocks(s);

  const beautified = tryBeautify(s);
  if (beautified) s = beautified;
  else s = s.replace(/\n{3,}/g, '\n\n');

  s = stripEmptyBlocks(s);
  s = s.replace(/--\[\[\s*Code generated using[\s\S]*?\]\]\s*/g, '');
  s = s.replace(/\n{3,}/g, '\n\n').replace(/[ \t]+$/gm, '');
  s = s.trim() + '\n';

  const header = opts.header || '-- readable recovery (beautified)\n\n';
  s = header + s.replace(/^--[^\n]*\n+/, '');
  return s.trim() + '\n';
}

module.exports = { makeReadable, tryBeautify, killLNames, fixBrokenIfs, stripAntiTamper, reconstructInstanceStub };
