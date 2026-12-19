// The editing iframe authorizes only this script by its CSP hash. Never insert
// user values into this code. Only small editing operations leave the frame.
const studioHtmlCanvasScript = r'''
(() => {
  document.addEventListener('DOMContentLoaded', () => {
    const body = document.body;
    const revision = body.getAttribute('data-hesabix-studio-revision');
    const attribute = 'data-hesabix-studio-node';
    const nodes = new Map(
      Array.from(body.querySelectorAll('[' + attribute + ']'),
        node => [Number(node.getAttribute(attribute)), node])
    );
    nodes.set(0, body);
    const nodeId = node => Number(node.getAttribute(attribute));
    const send = (action, data = {}) => {
      parent.postMessage(JSON.stringify({
        revision, action, scrollX: window.scrollX, scrollY: window.scrollY, ...data,
      }), '*');
    };

    const host = document.createElement('div');
    for (const [name, value] of Object.entries({
      position: 'fixed', inset: '0', 'z-index': '2147483647',
      'pointer-events': 'none', margin: '0', padding: '0',
    })) host.style.setProperty(name, value, 'important');
    const shadow = host.attachShadow({ mode: 'closed' });
    const outline = document.createElement('div');
    outline.style.cssText =
      'position:fixed;box-sizing:border-box;border:2px solid #126f72;pointer-events:none;';
    const button = (text, title, position, cursor) => {
      const handle = document.createElement('button');
      handle.type = 'button';
      handle.textContent = text;
      handle.title = title;
      handle.setAttribute('aria-label', title);
      handle.style.cssText =
        'position:absolute;box-sizing:border-box;width:24px;height:24px;' +
        'padding:0;border:1px solid white;border-radius:4px;background:#126f72;' +
        'color:white;font:16px sans-serif;pointer-events:auto;touch-action:none;' +
        'cursor:' + cursor + ';' + position;
      outline.append(handle);
      return handle;
    };
    const move = button('✥', body.dataset.hesabixStudioMove,
      'top:-12px;left:-12px;', 'grab');
    const add = button('+', body.dataset.hesabixStudioAdd,
      'top:-12px;right:-12px;', 'pointer');
    const resize = button('↘', body.dataset.hesabixStudioResize,
      'bottom:-12px;right:-12px;', 'nwse-resize');
    shadow.append(outline);
    body.append(host);

    let active = null;
    let editing = null;
    let gesture = null;
    let ignoreClick = false;
    const position = () => {
      outline.hidden = !active;
      if (!active) return;
      const rect = active.getBoundingClientRect();
      outline.hidden = rect.width === 0 || rect.height === 0;
      outline.style.left = rect.left + 'px';
      outline.style.top = rect.top + 'px';
      outline.style.width = rect.width + 'px';
      outline.style.height = rect.height + 'px';
      move.hidden = resize.hidden = active === body;
    };
    const selectable = target => {
      const node = target instanceof Element ? target.closest('[' + attribute + ']') : null;
      return node && nodes.get(nodeId(node)) === node ? node : null;
    };
    const select = node => {
      active = node;
      position();
      send('select', { node: nodeId(node) });
    };
    const finishText = cancel => {
      if (!editing) return;
      const { node, original } = editing;
      editing = null;
      const text = node.textContent;
      node.removeAttribute('contenteditable');
      if (cancel) node.textContent = original;
      else if (text !== original) send('text', { node: nodeId(node), text });
      position();
    };

    document.addEventListener('click', event => {
      if (ignoreClick) {
        event.preventDefault();
        event.stopPropagation();
        return;
      }
      if (event.target === host || editing?.node.contains(event.target)) return;
      event.preventDefault();
      const node = selectable(event.target);
      if (node) select(node);
    }, true);
    document.addEventListener('dragstart', event => event.preventDefault());
    document.addEventListener('dblclick', event => {
      const node = selectable(event.target);
      if (!node || node === body || node.childElementCount ||
          !/^(P|DIV|SPAN|H[1-6]|TD|TH|LI|STRONG|EM|B|I|LABEL|SMALL|A)$/.test(node.tagName)) return;
      event.preventDefault();
      select(node);
      editing = { node, original: node.textContent };
      node.setAttribute('contenteditable', 'plaintext-only');
      node.focus();
      const range = document.createRange();
      range.selectNodeContents(node);
      const selection = window.getSelection();
      selection.removeAllRanges();
      selection.addRange(range);
    });
    document.addEventListener('focusout', event => {
      if (editing?.node === event.target) finishText(false);
    });
    document.addEventListener('keydown', event => {
      if (!editing) return;
      if (event.key === 'Escape' || (event.key === 'Enter' && !event.shiftKey)) {
        event.preventDefault();
        finishText(event.key === 'Escape');
      }
    });

    add.addEventListener('click', () => {
      if (active) send('add', { node: nodeId(active) });
    });
    const begin = (handle, kind, event) => {
      if (!active || active === body || gesture || event.button !== 0) return;
      event.preventDefault();
      handle.setPointerCapture(event.pointerId);
      const rect = active.getBoundingClientRect();
      const computed = getComputedStyle(active);
      const parentStyle = getComputedStyle(active.parentElement);
      const horizontal = /flex/.test(parentStyle.display) &&
        parentStyle.flexDirection.startsWith('row');
      gesture = {
        pointer: event.pointerId, kind, node: active, rect,
        x: event.clientX, y: event.clientY,
        horizontal, reverse: (parentStyle.direction === 'rtl') !==
          parentStyle.flexDirection.endsWith('reverse'),
        inline: computed.display === 'inline',
        originalStyle: active.getAttribute('style'),
      };
    };
    const size = event => ({
      width: Math.min(8192, Math.max(12, Math.round(gesture.rect.width + event.clientX - gesture.x))),
      height: Math.min(8192, Math.max(12, Math.round(gesture.rect.height + event.clientY - gesture.y))),
    });
    const end = (event, cancel) => {
      const current = gesture;
      if (!current || current.pointer !== event.pointerId) return;
      const { node, kind, originalStyle, horizontal, inline, reverse } = current;
      const dragged = event.clientX !== current.x || event.clientY !== current.y;
      ignoreClick = !cancel && dragged;
      if (kind === 'resize') {
        if (originalStyle === null) node.removeAttribute('style');
        else node.setAttribute('style', originalStyle);
        if (!cancel && dragged) {
          send('resize', { node: nodeId(node), ...size(event), horizontal, inline });
        }
      } else if (!cancel && dragged) {
        let target = selectable(document.elementFromPoint(event.clientX, event.clientY));
        while (target && target.parentElement !== node.parentElement) target = target.parentElement;
        if (target && target !== node && nodes.get(nodeId(target)) === target) {
          const rect = target.getBoundingClientRect();
          const before = horizontal
            ? (event.clientX < rect.left + rect.width / 2) !== reverse
            : event.clientY < rect.top + rect.height / 2;
          send('move', { node: nodeId(node), target: nodeId(target), before });
        }
      }
      gesture = null;
      position();
    };
    for (const [handle, kind] of [[move, 'move'], [resize, 'resize']]) {
      handle.addEventListener('pointerdown', event => begin(handle, kind, event));
    }
    document.addEventListener('pointerdown', () => { ignoreClick = false; }, true);
    document.addEventListener('pointermove', event => {
      if (gesture?.pointer !== event.pointerId || gesture.kind !== 'resize') return;
      const { node, horizontal, inline } = gesture;
      const { width, height } = size(event);
      if (inline) node.style.setProperty('display', 'inline-block');
      node.style.setProperty('box-sizing', 'border-box');
      node.style.setProperty('width', width + 'px');
      node.style.setProperty('height', height + 'px');
      if (horizontal) node.style.setProperty('flex', '0 0 ' + width + 'px');
      position();
    }, true);
    document.addEventListener('pointerup', event => end(event, false), true);
    document.addEventListener('pointercancel', event => end(event, true), true);

    window.addEventListener('scroll', position, true);
    window.addEventListener('resize', position);
    window.addEventListener('message', event => {
      if (event.source !== parent || event.data?.revision !== revision) return;
      if (Number.isFinite(event.data.scrollX) && Number.isFinite(event.data.scrollY)) {
        window.scrollTo(event.data.scrollX, event.data.scrollY);
      }
      const next = nodes.get(event.data.selected) ?? null;
      if (editing && editing.node !== next) finishText(false);
      active = next;
      position();
    });
    window.addEventListener('load', position, { once: true });
    position();
    send('ready');
  }, { once: true });
})();
''';
