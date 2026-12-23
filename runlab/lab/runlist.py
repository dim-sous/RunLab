"""The lists on the left: a piece's runs -- one row each, a dot that ticks it shown, ``use`` and
a delete -- and the folders of pictures a Save wrote, each a row with a delete. RCWS's lists
(``lab/runlist.py``, 822b0cf): a run's row is its name alone, the dot in the colour its lines
wear while it is shown; what sets a run apart is the compare table's to say."""

from __future__ import annotations

from typing import Any, Callable, Optional

import param
from panel.custom import JSComponent

from .skin import LIST, SUGGEST

#: The row's actions.
_ROW = """
    const el = (tag, cls, text) => { const e = document.createElement(tag); e.className = cls;
      if (text !== undefined) e.textContent = text; return e; };
    const action = (cls, words, msg) => { const b = el('button', 'act ' + cls, words);
      b.addEventListener('click', e => { e.stopPropagation(); model.send_msg(msg); });
      return b; };
"""


class RunList(JSComponent):
    """``rows`` in (``name``, ``stale``, ``notes``, ``note`` and ``value`` --
    :func:`lab.view.run_rows`: a stale run's reason written under its name, under a readable one
    a line for each way its file departs from what its piece reads now, the note written on it,
    and at its right the number the list is sorted by -- and ``colour``, the colour a shown run's
    lines wear), ``shown`` out: the ticked names in the order they were ticked, toggled by a
    click on a readable row. A click on ``use`` or ``✕`` reaches :attr:`on_use` /
    :attr:`on_delete` with the run's name as a MESSAGE, not a parameter, so the same run asked
    twice reaches it twice. ``note`` (1.22) opens a one-line box under the name holding the run's
    note: Enter sends what it holds to :attr:`on_note`; Escape, ``note`` again or a press outside
    the box (1.28) shuts it, its words not kept; what is typed outlives a redraw of the list
    while the box is open. Every run carries every action (1.28), as its ``actions`` give them
    (:data:`lab.state.ACTIONS`): one it cannot take is greyed, and why is written under its
    name; a row is ticked by a click only where ``show`` can be taken."""

    rows = param.List(default=[], item_type=dict)
    shown = param.List(default=[], item_type=str)
    empty = param.String(default="", doc="what the list says when it lists no run")
    #: the list's own words (``lab.words``): ``use``, ``delete``, ``note``, and ``delete_label``
    #: and ``note_label``, which name a run's delete and its note's box for a screen reader by
    #: its ``{name}``
    words = param.Dict(default={})

    on_use: Optional[Callable[[str], None]] = None
    #: Enter in a run's note box (1.22): the run's name and what the box holds.
    on_note: Optional[Callable[[str, str], None]] = None
    #: A click on ``re-fly`` (from 1.12; on every run that can be read from 1.28, a run that
    #: matches its piece's code flown again as a check): the run's name, as a message.
    on_refly: Optional[Callable[[str], None]] = None
    on_delete: Optional[Callable[[str], None]] = None

    _stylesheets = [LIST]
    _esm = """
    export function render({ model }) {
      const root = document.createElement('div'); root.className = 'list';""" + _ROW + """
      let editing = null, draft = '';
      const draw = () => {
        root.replaceChildren();
        if (!model.rows.length) { root.append(el('div', 'empty', model.empty)); return; }
        let typing = null;
        for (const r of model.rows) {
          const shown = model.shown.includes(r.name);
          const row = el('div', 'run' + (r.stale ? ' stale' : '') + (shown ? ' shown' : ''));
          const dot = el('span', 'dot');
          if (shown && r.colour) { dot.style.background = r.colour; dot.style.borderColor = r.colour; }
          const main = el('div', 'main');
          if (r.value) {
            const top = el('div', 'top');
            top.append(el('div', 'name', r.name), el('span', 'value', r.value));
            main.append(top);
          } else {
            main.append(el('div', 'name', r.name));
          }
          if (r.note) main.append(el('div', 'remark', r.note));
          if (r.stale) main.append(el('div', 'why', r.stale));
          for (const note of (r.notes || [])) main.append(el('div', 'note', note));
          if (editing === r.name) {
            typing = el('input', 'notebox'); typing.type = 'text'; typing.value = draft;
            typing.setAttribute('aria-label', model.words.note_label.split('{name}').join(r.name));
            typing.addEventListener('click', e => e.stopPropagation());
            typing.addEventListener('input', () => { draft = typing.value; });
            typing.addEventListener('keydown', e => {
              e.stopPropagation();
              if (e.key === 'Enter') { editing = null; model.send_msg({ note: r.name, text: draft }); draw(); }
              else if (e.key === 'Escape') { editing = null; draw(); } });
            main.append(typing);
          }
          // every action on every run, as the run table gives it: greyed where it cannot act,
          // and why written once under the name (1.28)
          const acts = r.actions || {};
          const off = (button, name) => { if (acts[name]) { button.disabled = true;
            button.classList.add('off'); } return button; };
          const write = off(el('button', 'act write', model.words.note), 'note');
          write.addEventListener('click', e => {
            e.stopPropagation(); if (write.disabled) return;
            if (editing === r.name) editing = null; else { editing = r.name; draft = r.note || ''; }
            draw(); });
          const use = off(action('use', model.words.use, { use: r.name }), 'use');
          main.append(off(action('refly', model.words.refly, { refly: r.name }), 'refly'));
          for (const why of [...new Set(Object.values(acts).filter(w => w))])
            main.append(el('div', 'why', why));
          row.append(dot, main, write, use);
          if (!acts.show) row.addEventListener('click', () => {
            const s = model.shown.slice(); const i = s.indexOf(r.name);
            if (i >= 0) s.splice(i, 1); else s.push(r.name);
            model.shown = s; });
          const del = action('del', model.words.delete, { delete: r.name });
          del.setAttribute('aria-label', model.words.delete_label.split('{name}').join(r.name));
          row.append(del);
          root.append(row);
        }
        if (typing) typing.focus();
      };
      // a press outside the open note box shuts it, its words not kept (1.28); a press on a
      // note button is that button's own to answer
      document.addEventListener('mousedown', e => {
        if (editing === null) return;
        const path = e.composedPath();
        if (path.some(n => n.classList && (n.classList.contains('notebox')
                                           || n.classList.contains('write')))) return;
        editing = null; draw(); });
      for (const p of ['rows', 'shown', 'empty']) model.on(p, draw);
      draw();
      return root;
    }
    """

    def _handle_msg(self, msg: Any) -> None:
        if not isinstance(msg, dict):
            return
        if isinstance(msg.get("use"), str) and self.on_use is not None:
            self.on_use(msg["use"])
        if isinstance(msg.get("refly"), str) and self.on_refly is not None:
            self.on_refly(msg["refly"])
        elif isinstance(msg.get("delete"), str) and self.on_delete is not None:
            self.on_delete(msg["delete"])
        elif (isinstance(msg.get("note"), str) and isinstance(msg.get("text"), str)
              and self.on_note is not None):
            self.on_note(msg["note"], msg["text"])


class SavedList(JSComponent):
    """``rows`` in (``name``, ``when`` -- its date and what it holds -- and ``pictures``, their
    names): the folders of saved pictures, each a flat row with a delete that reaches
    :attr:`on_delete` with the folder's name as a message. BESS's ``StillList``, the pictures'
    names written under the folder's instead of on its hover: this page wears no hover but a
    greyed control's."""

    rows = param.List(default=[], item_type=dict)
    empty = param.String(default="")
    #: the list's own words (``lab.words``): ``delete``, and ``delete_label``, which names a
    #: folder's delete for a screen reader by its ``{name}``
    words = param.Dict(default={})

    on_delete: Optional[Callable[[str], None]] = None

    _stylesheets = [LIST]
    _esm = """
    export function render({ model }) {
      const root = document.createElement('div'); root.className = 'list';""" + _ROW + """
      const draw = () => {
        root.replaceChildren();
        if (!model.rows.length) { root.append(el('div', 'empty', model.empty)); return; }
        for (const r of model.rows) {
          const row = el('div', 'run flat');
          const main = el('div', 'main');
          main.append(el('div', 'name', r.name), el('div', 'when', r.when),
                      el('div', 'note', r.pictures));
          const del = action('del', model.words.delete, { delete: r.name });
          del.setAttribute('aria-label', model.words.delete_label.split('{name}').join(r.name));
          row.append(main, del);
          root.append(row);
        }
      };
      for (const p of ['rows', 'empty']) model.on(p, draw);
      draw();
      return root;
    }
    """

    def _handle_msg(self, msg: Any) -> None:
        if isinstance(msg, dict) and isinstance(msg.get("delete"), str) and self.on_delete:
            self.on_delete(msg["delete"])



class FilterBox(JSComponent):
    """The run filter's box (1.21): ``value_input`` is what it holds, on every key, both ways;
    ``placeholder`` its hint. While a name is typed -- the word at the caret, not after an
    operator -- a list under it offers the ``suggestions`` (:func:`lab.view.filter_names`) whose
    name or label holds that word, in any case, at most :attr:`SHOWN`; a click, or Enter or Tab
    on the one ↓/↑ marks, puts the name in the word's place and a space after it. Escape shuts
    the list. Under the box (1.27), :attr:`pick_words` opens the ``picks``
    (:func:`lab.view.pick_values`): each setting that differs among the listed runs, its values
    and how many runs hold each; a click on one reaches :attr:`on_pick` with the setting's name
    and the value as a condition types it, as a message."""

    value_input = param.String(default="")
    placeholder = param.String(default="")
    suggestions = param.List(default=[], item_type=dict)
    picks = param.List(default=[], item_type=dict)
    pick_words = param.String(default="")

    #: A click on a value under the box: the setting's name and the value as typed.
    on_pick: Optional[Callable[[str, str], None]] = None

    #: The most suggestions the list shows at once.
    SHOWN = 8

    _stylesheets = [SUGGEST]
    _esm = """
    export function render({ model }) {
      const root = document.createElement('div'); root.className = 'filter';
      const box = document.createElement('input'); box.type = 'text'; box.className = 'bk-input';
      box.spellcheck = false; box.autocomplete = 'off';
      const list = document.createElement('div'); list.className = 'suggest';
      const fold = document.createElement('button'); fold.type = 'button'; fold.className = 'fold';
      const picks = document.createElement('div'); picks.className = 'picks';
      let open = false;
      const drawPicks = () => {
        fold.textContent = (open ? '\u25be ' : '\u25b8 ') + model.pick_words;
        fold.style.display = model.picks.length ? '' : 'none';
        picks.replaceChildren();
        picks.style.display = open && model.picks.length ? 'block' : 'none';
        for (const p of model.picks) {
          const row = document.createElement('div'); row.className = 'pickrow';
          const label = document.createElement('span'); label.className = 'pl'; label.textContent = p.label;
          row.append(label);
          for (const v of p.values) {
            const chip = document.createElement('button'); chip.type = 'button'; chip.className = 'chip';
            chip.textContent = v.shown + ' (' + v.count + ')';
            chip.addEventListener('click', () => model.send_msg({ pick: p.name, typed: v.typed }));
            row.append(chip);
          }
          picks.append(row);
        }
      };
      fold.addEventListener('click', () => { open = !open; drawPicks(); });
      root.append(box, list, fold, picks);
      let found = [], marked = 0;
      // the word at the caret, where a name goes: not after an operator (a value goes there)
      const word = () => {
        const before = box.value.slice(0, box.selectionStart);
        const m = before.match(/([\\w.]*)$/);
        const ahead = before.slice(0, before.length - m[1].length).trimEnd();
        return (m[1] && !/[<>=!]$/.test(ahead)) ? m[1] : '';
      };
      const shut = () => { found = []; list.replaceChildren(); list.style.display = 'none'; };
      const draw = () => {
        list.replaceChildren();
        found.forEach((s, i) => {
          const row = document.createElement('div'); row.className = 'pick' + (i === marked ? ' on' : '');
          for (const [cls, text] of [['name', s.name], ['label', s.label], ['group', s.group]]) {
            const e = document.createElement('span'); e.className = cls; e.textContent = text; row.append(e); }
          row.addEventListener('mousedown', e => { e.preventDefault(); take(s.name); });
          list.append(row);
        });
        list.style.display = found.length ? 'block' : 'none';
      };
      const look = () => {
        const w = word().toLowerCase();
        found = !w ? [] : model.suggestions.filter(s => s.name.toLowerCase().includes(w)
          || s.label.toLowerCase().includes(w)).slice(0, """ + str(SHOWN) + """);
        marked = 0; draw();
      };
      const take = name => {
        const at = box.selectionStart, w = word();
        box.value = box.value.slice(0, at - w.length) + name + ' ' + box.value.slice(at);
        const caret = at - w.length + name.length + 1;
        box.setSelectionRange(caret, caret); box.focus();
        model.value_input = box.value; shut();
      };
      box.addEventListener('input', () => { model.value_input = box.value; look(); });
      box.addEventListener('keydown', e => {
        if (!found.length) return;
        if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
          marked = (marked + (e.key === 'ArrowDown' ? 1 : found.length - 1)) % found.length; draw();
        } else if (e.key === 'Enter' || e.key === 'Tab') { take(found[marked].name); }
        else if (e.key === 'Escape') { shut(); }
        else return;
        e.preventDefault();
      });
      box.addEventListener('blur', shut);
      const sync = () => { if (box.value !== model.value_input) box.value = model.value_input; };
      const hint = () => { box.placeholder = model.placeholder; };
      model.on('value_input', sync); model.on('placeholder', hint);
      model.on('picks', drawPicks); model.on('pick_words', drawPicks);
      sync(); hint(); shut(); drawPicks();
      return root;
    }
    """

    def _handle_msg(self, msg: Any) -> None:
        if (isinstance(msg, dict) and isinstance(msg.get("pick"), str)
                and isinstance(msg.get("typed"), str) and self.on_pick is not None):
            self.on_pick(msg["pick"], msg["typed"])
