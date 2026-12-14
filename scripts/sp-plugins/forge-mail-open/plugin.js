// Forge Mail Open — permanent Links & Files row + header button.
//
// Links & Files: LINK attachment titled "Open in Mail" (mail icon) pointing at
// mid:<Message-Id>. SP allowlists mid: and opens it via the OS (no browser).
// On macOS, Forge Mid Open.app maps mid: → Apple Mail by Message-Id.
//
// Header button: opens Apple Mail by Message-Id via AppleScript (no browser).

const URI_COMMENT = /<!--\s*forge:uri:([^\s*]+?)\s*-->/i;
const URI_BRACKET = /\[forge:uri:([^\]]+)\]/i;
const BARE_MESSAGE = /(?:^|\n)\s*(message:[^\s]+)/i;
const BARE_MID = /(?:^|\n)\s*(mid:[^\s)]+)/i;
const MD_MID = /\[([^\]]*)\]\((mid:[^)\s]+)\)/i;
const ATTACH_TITLE = 'Open in Mail';

function normalizeMailUri(uri) {
  const text = (uri || '').trim();
  const lower = text.toLowerCase();
  if (lower.startsWith('message://')) return text;
  if (lower.startsWith('message:')) {
    return 'message://' + text.slice('message:'.length).replace(/^\/+/, '');
  }
  if (lower.startsWith('mid:')) {
    return messageUriFromMid(text);
  }
  return text;
}

function messageIdFromUri(uri) {
  let text = String(uri || '').trim();
  const lower = text.toLowerCase();
  if (lower.startsWith('mid:')) {
    text = text.slice(4).replace(/^\/+/, '');
  } else if (lower.startsWith('message:')) {
    text = text.slice(text.toLowerCase().indexOf('message:') + 8).replace(/^\/+/, '');
  }
  try {
    text = decodeURIComponent(text);
  } catch (err) {
    /* keep raw */
  }
  return text.replace(/^</, '').replace(/>$/, '').trim();
}

function messageUriFromMid(midUrl) {
  const mid = messageIdFromUri(midUrl);
  if (!mid) return '';
  const encoded = encodeURIComponent(mid).replace(/%40/g, '@').replace(/%2B/gi, '+');
  return 'message://%3c' + encoded + '%3e';
}

function midUri(mailUri) {
  const mid = messageIdFromUri(mailUri);
  if (!mid) return '';
  // Keep common Message-Id characters readable; encode the rest.
  const encoded = encodeURIComponent(mid)
    .replace(/%40/g, '@')
    .replace(/%2B/gi, '+')
    .replace(/%2D/gi, '-')
    .replace(/%2E/gi, '.')
    .replace(/%5F/gi, '_');
  return 'mid:' + encoded;
}

function parseMailUri(notes) {
  const text = notes || '';
  const uriComment = text.match(URI_COMMENT);
  if (uriComment) return normalizeMailUri(uriComment[1].trim());
  const uriBracket = text.match(URI_BRACKET);
  if (uriBracket) return normalizeMailUri(uriBracket[1].trim());
  const mdMid = text.match(MD_MID);
  if (mdMid) return normalizeMailUri(mdMid[2].trim());
  const bareMid = text.match(BARE_MID);
  if (bareMid) return normalizeMailUri(bareMid[1].trim());
  const bare = text.match(BARE_MESSAGE);
  if (bare) return normalizeMailUri(bare[1].trim());
  return null;
}

function errorMessage(result) {
  if (!result) return 'no result';
  const err = result.error;
  if (!err) return 'nodeExecution failed';
  if (typeof err === 'string') return err;
  if (err.code === 'NO_CONSENT' || err.code === 'PERMISSION_DENIED') {
    return 'Allow Node execution for Forge Mail Open (Settings → Plugins), then try again.';
  }
  return err.message || String(err);
}

function attachmentId(mid) {
  let slug = 'mail';
  try {
    // Stable short id from Message-Id characters.
    slug = String(mid || 'mail')
      .replace(/[^A-Za-z0-9]/g, '')
      .slice(0, 10);
  } catch (err) {
    /* ignore */
  }
  return 'forgeMail' + (slug || 'mail');
}

function findOpenInMailAttachment(attachments) {
  const atts = Array.isArray(attachments) ? attachments : [];
  return atts.find((a) => a && a.title === ATTACH_TITLE) || null;
}

async function ensureMailAttachment(task) {
  if (!task || !task.id || typeof PluginAPI.updateTask !== 'function') {
    return { ok: false, reason: 'no task' };
  }
  const mailUri = parseMailUri(task.notes || '');
  if (!mailUri) {
    return { ok: false, reason: 'no mail uri' };
  }
  const link = midUri(mailUri);
  if (!link) {
    return { ok: false, reason: 'empty Message-Id' };
  }
  const mid = messageIdFromUri(mailUri);
  const atts = Array.isArray(task.attachments) ? task.attachments.slice() : [];
  const current = findOpenInMailAttachment(atts);
  if (
    current &&
    current.type === 'LINK' &&
    String(current.path || '') === link
  ) {
    return { ok: true, skipped: true, path: link };
  }
  const nextAtt = {
    id: (current && current.id) || attachmentId(mid),
    type: 'LINK',
    title: ATTACH_TITLE,
    path: link,
    icon: 'mail_outline',
  };
  const without = atts.filter((a) => !(a && a.title === ATTACH_TITLE));
  without.push(nextAtt);
  try {
    await PluginAPI.updateTask(task.id, { attachments: without });
    return { ok: true, updated: true, path: link };
  } catch (err) {
    return {
      ok: false,
      reason: err && err.message ? err.message : String(err),
    };
  }
}

async function openMailByMessageId(mailUri) {
  const uri = normalizeMailUri(mailUri);
  if (!uri.toLowerCase().startsWith('message:')) {
    return { ok: false, reason: 'refusing non-mail URI' };
  }
  const mid = messageIdFromUri(uri);
  if (!mid) {
    return { ok: false, reason: 'could not decode Message-Id' };
  }
  if (typeof PluginAPI.executeNodeScript !== 'function') {
    return {
      ok: false,
      reason: 'executeNodeScript unavailable — re-upload plugin with Node permission.',
    };
  }
  const result = await PluginAPI.executeNodeScript({
    script: `
      const { execFileSync } = require('child_process');
      const mid = args[0];
      if (typeof mid !== 'string' || !mid.includes('@')) {
        throw new Error('refusing invalid Message-Id');
      }
      // Prefer Launch Services message:// (no Automation TCC). Fall back to
      // AppleScript only if open fails.
      const encoded = encodeURIComponent(mid).replace(/%40/g, '@').replace(/%2B/gi, '+');
      const messageURL = 'message://%3c' + encoded + '%3e';
      try {
        execFileSync('/usr/bin/open', [messageURL], { timeout: 10000, encoding: 'utf8' });
        return { opened: true, via: 'open' };
      } catch (openErr) {
        const script = [
          'on run argv',
          '  set mid to item 1 of argv',
          '  tell application "Mail"',
          '    set found to missing value',
          '    set boxNames to {"Inbox", "INBOX", "Sent Messages", "Sent", "Archive", "All Mail"}',
          '    repeat with acct in every account',
          '      repeat with boxName in boxNames',
          '        try',
          '          set mb to mailbox boxName of acct',
          '          set hits to (messages of mb whose message id is mid)',
          '          if (count of hits) > 0 then',
          '            set found to item 1 of hits',
          '            exit repeat',
          '          end if',
          '        end try',
          '      end repeat',
          '      if found is not missing value then exit repeat',
          '    end repeat',
          '    if found is missing value then error "Mail message not found for Message-Id"',
          '    open found',
          '    activate',
          '  end tell',
          'end run',
        ].join('\\n');
        const out = execFileSync('/usr/bin/osascript', ['-e', script, '--', mid], {
          timeout: 25000,
          encoding: 'utf8',
        });
        return { opened: true, via: 'osascript', out: String(out || '').trim() };
      }
    `,
    args: [mid],
    timeout: 30000,
  });
  if (result && result.success) {
    return { ok: true };
  }
  return { ok: false, reason: errorMessage(result) };
}

async function openSelectedMail() {
  let task = null;
  try {
    task = await PluginAPI.getSelectedTask();
  } catch (err) {
    console.warn('getSelectedTask failed', err);
  }
  if (!task) {
    PluginAPI.showSnack({
      msg: 'Select a task with a Mail link first.',
      type: 'ERROR',
    });
    return;
  }
  const mailUri = parseMailUri(task.notes || '');
  if (!mailUri) {
    PluginAPI.showSnack({
      msg: 'No <!-- forge:uri:message://… --> on this task. Re-capture with Forge.',
      type: 'ERROR',
    });
    return;
  }

  await ensureMailAttachment(task);

  const direct = await openMailByMessageId(mailUri);
  if (direct.ok) {
    PluginAPI.showSnack({ msg: 'Opened in Mail', type: 'SUCCESS' });
    return;
  }
  console.warn('forge-mail-open: open failed', direct.reason);
  PluginAPI.showSnack({
    msg: String(direct.reason || 'Could not open Mail'),
    type: 'ERROR',
  });
}

async function syncTaskIfMail(taskOrId) {
  let task = taskOrId;
  if (typeof taskOrId === 'string') {
    try {
      const tasks = await PluginAPI.getTasks();
      task = (tasks || []).find((t) => t && t.id === taskOrId) || null;
    } catch (err) {
      console.warn('forge-mail-open: getTasks failed', err);
      return;
    }
  }
  if (!task || !parseMailUri(task.notes || '')) return;
  const result = await ensureMailAttachment(task);
  if (!result.ok && result.reason && result.reason !== 'no mail uri') {
    console.warn('forge-mail-open: ensure attachment', result.reason);
  }
}

async function syncAllMailTasks() {
  if (typeof PluginAPI.getTasks !== 'function') return;
  let tasks = [];
  try {
    tasks = (await PluginAPI.getTasks()) || [];
  } catch (err) {
    console.warn('forge-mail-open: getTasks failed', err);
    return;
  }
  let updated = 0;
  for (const task of tasks) {
    if (!parseMailUri(task.notes || '')) continue;
    const result = await ensureMailAttachment(task);
    if (result.ok && result.updated) updated += 1;
  }
  if (updated > 0) {
    console.log('forge-mail-open: synced Links & Files on', updated, 'mail task(s)');
  }
}

function registerHeader() {
  if (window.__FORGE_MAIL_OPEN_BTN__) {
    console.log('forge-mail-open: header button already registered; skip');
    return;
  }
  window.__FORGE_MAIL_OPEN_BTN__ = true;
  PluginAPI.registerHeaderButton({
    label: 'Open in Mail',
    icon: 'mail_outline',
    onClick: () => {
      openSelectedMail().catch((err) => {
        console.error('forge-mail-open failed', err);
        PluginAPI.showSnack({
          msg:
            'Open in Mail failed: ' +
            (err && err.message ? err.message : String(err)),
          type: 'ERROR',
        });
      });
    },
  });
}

function registerHooks() {
  const hooks = PluginAPI.Hooks || {};
  const taskUpdate = hooks.TASK_UPDATE || 'taskUpdate';
  const currentChange = hooks.CURRENT_TASK_CHANGE || 'currentTaskChange';
  if (typeof PluginAPI.registerHook !== 'function') return;
  try {
    PluginAPI.registerHook(taskUpdate, (payload) => {
      const task = payload && (payload.task || payload);
      syncTaskIfMail(task).catch((err) =>
        console.warn('forge-mail-open: taskUpdate sync', err),
      );
    });
  } catch (err) {
    console.warn('forge-mail-open: registerHook taskUpdate', err);
  }
  try {
    PluginAPI.registerHook(currentChange, () => {
      PluginAPI.getSelectedTask()
        .then((task) => syncTaskIfMail(task))
        .catch((err) => console.warn('forge-mail-open: currentTaskChange', err));
    });
  } catch (err) {
    console.warn('forge-mail-open: registerHook currentChange', err);
  }
}

function boot() {
  registerHeader();
  registerHooks();
  syncAllMailTasks().catch((err) =>
    console.warn('forge-mail-open: initial sync', err),
  );
  console.log(
    'forge-mail-open: Links & Files mid: LINK + header button (Message-Id open)',
  );
}

if (typeof PluginAPI.onReady === 'function') {
  PluginAPI.onReady(() => boot());
} else {
  boot();
}
