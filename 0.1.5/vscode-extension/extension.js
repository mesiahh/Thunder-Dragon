// Thunder Dragon for VS Code: run, check, meditate, hovers and quick fixes.
const vscode = require('vscode');
const cp = require('child_process');
const path = require('path');
const fs = require('fs');

const LANG = 'thunderdragon';
let ext;               // extension context
let diagnostics;       // DiagnosticCollection
let output;            // OutputChannel
let statusItem;        // StatusBarItem
let pythonCache;       // { cmd, pre } or null
let keywordTable = {}; // keyword -> [realm, equivalent, meaning]
const timers = new Map();
let runTerminal;

// ---------------- Python / interpreter discovery ----------------
function config() {
  return vscode.workspace.getConfiguration('thunderDragon');
}

function interpreterEnv() {
  const env = Object.assign({}, process.env, { PYTHONIOENCODING: 'utf-8', PYTHONUTF8: '1' });
  if (config().get('useBundledInterpreter', true)) {
    const dir = path.join(ext.extensionPath, 'interpreter');
    env.PYTHONPATH = env.PYTHONPATH ? dir + path.delimiter + env.PYTHONPATH : dir;
  }
  return env;
}

function findPython() {
  if (pythonCache !== undefined) return pythonCache;
  const configured = (config().get('pythonPath') || '').trim();
  const candidates = configured
    ? [[configured, []]]
    : process.platform === 'win32'
      ? [['py', ['-3']], ['python', []], ['python3', []]]
      : [['python3', []], ['python', []]];
  for (const [cmd, pre] of candidates) {
    try {
      const r = cp.spawnSync(cmd, [...pre, '--version'], { encoding: 'utf8', timeout: 8000, windowsHide: true });
      const text = `${r.stdout || ''}${r.stderr || ''}`;
      const m = /Python 3\.(\d+)/.exec(text);
      if (r.status === 0 && m && Number(m[1]) >= 8) {
        pythonCache = { cmd, pre };
        return pythonCache;
      }
    } catch (e) { /* try next */ }
  }
  pythonCache = null;
  return null;
}

function tdInvocation(args) {
  if (!config().get('useBundledInterpreter', true)) {
    return { cmd: config().get('tdCommand') || 'td', args };
  }
  const py = findPython();
  if (!py) return null;
  return { cmd: py.cmd, args: [...py.pre, '-m', 'td', ...args] };
}

function warnNoPython() {
  vscode.window.showErrorMessage(
    'Thunder Dragon needs Python 3.8 or newer. Install it from python.org (tick "Add Python to PATH"), ' +
    'or set "thunderDragon.pythonPath" in Settings.', 'Open Settings', 'Get Python'
  ).then((choice) => {
    if (choice === 'Open Settings') vscode.commands.executeCommand('workbench.action.openSettings', 'thunderDragon.pythonPath');
    if (choice === 'Get Python') vscode.env.openExternal(vscode.Uri.parse('https://www.python.org/downloads/'));
  });
}

// ---------------- Commands ----------------
async function runProgram(uri) { return launch(uri, 'run'); }
async function tribulateProgram(uri) { return launch(uri, 'tribulate'); }

async function launch(uri, mode) {
  const editor = vscode.window.activeTextEditor;
  let doc = uri ? await vscode.workspace.openTextDocument(uri) : editor && editor.document;
  if (!doc || doc.languageId !== LANG) {
    vscode.window.showWarningMessage('Open a Thunder Dragon (.tdr) file to run it.');
    return;
  }
  if (doc.isUntitled) {
    const saved = await doc.save();
    if (!saved) return;
    doc = vscode.window.activeTextEditor.document;
    if (doc.isUntitled) return;
  } else if (doc.isDirty) {
    await doc.save();
  }
  const runArgs = [mode, doc.fileName];
  if (config().get('pauseAfterRun', true)) runArgs.push('--pause');
  const inv = tdInvocation(runArgs);
  if (!inv) return warnNoPython();
  if (runTerminal) runTerminal.dispose();
  runTerminal = vscode.window.createTerminal({
    name: `${mode === 'run' ? 'Thunder Dragon' : 'Tribulations'}: ${path.basename(doc.fileName)}`,
    shellPath: inv.cmd,
    shellArgs: inv.args,
    cwd: path.dirname(doc.fileName),
    env: interpreterEnv(),
    iconPath: new vscode.ThemeIcon('zap'),
  });
  runTerminal.show(false);
}

function openMeditation() {
  const inv = tdInvocation(['meditate']);
  if (!inv) return warnNoPython();
  const folder = vscode.workspace.workspaceFolders && vscode.workspace.workspaceFolders[0];
  const t = vscode.window.createTerminal({
    name: 'Meditation Chamber',
    shellPath: inv.cmd,
    shellArgs: inv.args,
    cwd: folder ? folder.uri.fsPath : undefined,
    env: interpreterEnv(),
    iconPath: new vscode.ThemeIcon('flame'),
  });
  t.show(false);
}

async function newProgram() {
  const doc = await vscode.workspace.openTextDocument({
    language: LANG,
    content: '~~ my_program.tdr: describe what this program does\nrealm foundation   ~~ the beginner realm; remove this line to use every feature\n\nawaken {\n    seal name = inquire("What is your name? ")\n    proclaim("Welcome to the sect, {name}!")\n}\n',
  });
  await vscode.window.showTextDocument(doc);
}

function explainCode(code) {
  const inv = tdInvocation(['explain', code]);
  if (!inv) return warnNoPython();
  const r = cp.spawnSync(inv.cmd, inv.args, { encoding: 'utf8', env: interpreterEnv(), windowsHide: true });
  output.clear();
  output.appendLine(r.stdout || r.stderr || `No explanation for ${code}.`);
  output.show(true);
}

async function showKeywords() {
  const rows = Object.entries(keywordTable)
    .map(([k, [realm, eq, meaning]]) => `| \`${k}\` | ${realm} | ${eq} | ${meaning} |`);
  const md = '# Thunder Dragon keywords\n\nEach keyword opens in a realm: foundation, then qi_gathering, bone_tempering and profound_heaven. A file with no realm line uses profound_heaven (everything).\n\n' +
    '| Keyword | Realm | Like | Meaning |\n|---|---|---|---|\n' + rows.join('\n') + '\n';
  const doc = await vscode.workspace.openTextDocument({ language: 'markdown', content: md });
  await vscode.commands.executeCommand('markdown.showPreview', doc.uri);
}

// ---------------- Diagnostics ----------------
function scheduleCheck(doc, delay) {
  if (doc.languageId !== LANG) return;
  const key = doc.uri.toString();
  clearTimeout(timers.get(key));
  timers.set(key, setTimeout(() => checkDocument(doc), delay));
}

function checkDocument(doc) {
  if (doc.isClosed || doc.languageId !== LANG) return;
  const checkArgs = ['check', '--json', '--stdin'];
  if (!doc.isUntitled && doc.uri.scheme === 'file') checkArgs.push('--path', doc.fileName);
  const inv = tdInvocation(checkArgs);
  if (!inv) { diagnostics.set(doc.uri, []); return; }
  const version = doc.version;
  let out = '';
  let proc;
  try {
    proc = cp.spawn(inv.cmd, inv.args, { env: interpreterEnv(), windowsHide: true });
  } catch (e) { return; }
  proc.stdout.on('data', (d) => { out += d.toString('utf8'); });
  proc.on('error', () => {});
  proc.on('close', () => {
    if (doc.version !== version) return; // stale result
    let items;
    try { items = JSON.parse(out); } catch (e) { return; }
    const list = items.map((it) => {
      const line = Math.max(0, it.line - 1);
      const maxCol = line < doc.lineCount ? doc.lineAt(line).text.length : 0;
      const start = Math.min(Math.max(0, it.col - 1), maxCol);
      const end = Math.min(Math.max(start + 1, it.endCol - 1), Math.max(maxCol, start + 1));
      const range = new vscode.Range(line, start, line, end);
      const msg = it.mentor ? `${it.message}\nmentor: ${it.mentor}` : it.message;
      const sev = it.severity === 'warning' ? vscode.DiagnosticSeverity.Warning : vscode.DiagnosticSeverity.Error;
      const diag = new vscode.Diagnostic(range, msg, sev);
      diag.code = it.code;
      diag.source = 'Thunder Dragon';
      if (it.sealLine) diag.sealLine = it.sealLine;
      return diag;
    });
    diagnostics.set(doc.uri, list);
  });
  proc.stdin.on('error', () => {});
  proc.stdin.end(doc.getText(), 'utf8');
}

// ---------------- Quick fixes ----------------
class TDCodeActions {
  provideCodeActions(doc, range, context) {
    const actions = [];
    for (const diag of context.diagnostics) {
      if (diag.source !== 'Thunder Dragon') continue;
      const code = typeof diag.code === 'object' ? diag.code.value : diag.code;
      if (code === 'TD-E104' && diag.sealLine) {
        const lineIdx = diag.sealLine - 1;
        const text = doc.lineAt(lineIdx).text;
        const m = /^(\s*)seal\b/.exec(text);
        if (m) {
          const fix = new vscode.CodeAction("Change 'seal' to 'flow' so the value can change", vscode.CodeActionKind.QuickFix);
          fix.edit = new vscode.WorkspaceEdit();
          fix.edit.replace(doc.uri, new vscode.Range(lineIdx, m[1].length, lineIdx, m[1].length + 4), 'flow');
          fix.diagnostics = [diag];
          fix.isPreferred = true;
          actions.push(fix);
        }
      }
      if (code === 'TD-S004') {
        const fix = new vscode.CodeAction('Remove the semicolon', vscode.CodeActionKind.QuickFix);
        fix.edit = new vscode.WorkspaceEdit();
        fix.edit.delete(doc.uri, diag.range);
        fix.diagnostics = [diag];
        fix.isPreferred = true;
        actions.push(fix);
      }
      if (code === 'TD-R001' && /no realm line/.test(diag.message)) {
        const fix = new vscode.CodeAction("Add 'realm foundation' at the top", vscode.CodeActionKind.QuickFix);
        fix.edit = new vscode.WorkspaceEdit();
        fix.edit.insert(doc.uri, new vscode.Position(0, 0), 'realm foundation\n\n');
        fix.diagnostics = [diag];
        actions.push(fix);
      }
      if (code) {
        const ex = new vscode.CodeAction(`Explain ${code}`, vscode.CodeActionKind.QuickFix);
        ex.command = { command: 'thunderDragon.explain', title: `Explain ${code}`, arguments: [code] };
        ex.diagnostics = [diag];
        actions.push(ex);
      }
    }
    return actions;
  }
}

// ---------------- Hovers ----------------
class TDHover {
  provideHover(doc, position) {
    const range = doc.getWordRangeAtPosition(position, /[A-Za-z_][A-Za-z0-9_]*/);
    if (!range) return null;
    const word = doc.getText(range);
    const entry = keywordTable[word];
    if (!entry) return null;
    const [realm, eq, meaning] = entry;
    const md = new vscode.MarkdownString();
    md.appendMarkdown(`**${word}** — like \`${eq}\`\n\n${meaning}\n\n*Realm:* ${realm}`);
    if (realm !== 'foundation') md.appendMarkdown(` *(unlocked from the ${realm} realm upward)*`);
    return new vscode.Hover(md, range);
  }
}

// ---------------- Status bar ----------------
function updateStatus() {
  const editor = vscode.window.activeTextEditor;
  if (!editor || editor.document.languageId !== LANG) { statusItem.hide(); return; }
  const first = editor.document.getText(new vscode.Range(0, 0, Math.min(editor.document.lineCount, 30), 0));
  const m = /^\s*realm\s+([a-z_]+)/m.exec(first);
  statusItem.text = `$(zap) TD: ${m ? m[1] : 'profound_heaven'}`;
  statusItem.tooltip = 'Thunder Dragon — click to run this program (F5)';
  statusItem.show();
}

// ---------------- Activation ----------------
function activate(context) {
  ext = context;
  try {
    keywordTable = JSON.parse(fs.readFileSync(path.join(context.extensionPath, 'keywords.json'), 'utf8'));
  } catch (e) { keywordTable = {}; }
  diagnostics = vscode.languages.createDiagnosticCollection('thunderdragon');
  output = vscode.window.createOutputChannel('Thunder Dragon');
  statusItem = vscode.window.createStatusBarItem(vscode.StatusBarAlignment.Left, 50);
  statusItem.command = 'thunderDragon.run';

  context.subscriptions.push(
    diagnostics, output, statusItem,
    vscode.commands.registerCommand('thunderDragon.run', runProgram),
    vscode.commands.registerCommand('thunderDragon.tribulate', tribulateProgram),
    vscode.commands.registerCommand('thunderDragon.check', () => {
      const ed = vscode.window.activeTextEditor;
      if (ed) checkDocument(ed.document);
      vscode.commands.executeCommand('workbench.actions.view.problems');
    }),
    vscode.commands.registerCommand('thunderDragon.meditate', openMeditation),
    vscode.commands.registerCommand('thunderDragon.newProgram', newProgram),
    vscode.commands.registerCommand('thunderDragon.explain', explainCode),
    vscode.commands.registerCommand('thunderDragon.keywords', showKeywords),
    vscode.languages.registerCodeActionsProvider(LANG, new TDCodeActions(), { providedCodeActionKinds: [vscode.CodeActionKind.QuickFix] }),
    vscode.languages.registerHoverProvider(LANG, new TDHover()),
    vscode.workspace.onDidOpenTextDocument((d) => scheduleCheck(d, 50)),
    vscode.workspace.onDidSaveTextDocument((d) => scheduleCheck(d, 10)),
    vscode.workspace.onDidChangeTextDocument((e) => {
      if (config().get('checkWhileTyping', true)) scheduleCheck(e.document, 500);
    }),
    vscode.workspace.onDidCloseTextDocument((d) => diagnostics.delete(d.uri)),
    vscode.workspace.onDidChangeConfiguration((e) => {
      if (e.affectsConfiguration('thunderDragon')) pythonCache = undefined;
    }),
    vscode.window.onDidChangeActiveTextEditor(updateStatus),
    vscode.window.onDidCloseTerminal((t) => { if (t === runTerminal) runTerminal = undefined; }),
  );
  vscode.workspace.textDocuments.forEach((d) => scheduleCheck(d, 50));
  updateStatus();
}

function deactivate() {}

module.exports = { activate, deactivate };
