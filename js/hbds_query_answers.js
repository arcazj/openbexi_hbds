import { createPagination } from './hbds_pagination.js';

function node(tag, text) {
  const element = document.createElement(tag);
  if (text !== undefined) element.textContent = text;
  return element;
}

function display(value) {
  if (typeof value === 'string') return value;
  if (value && value.id && value.type) return value.name || value.id;
  return JSON.stringify(value);
}

export function renderAnswers(container, packet, {size, page, locate, locatable}) {
  container.replaceChildren();
  function ref(value, label) {
    const name = label || value.name || value.type + ' ' + value.id;
    if (!locatable) return node('span', name);
    const button = node('button', name);
    button.type = 'button';
    button.className = 'hbq-ref';
    button.title = 'Locate ' + name + ' in the diagram';
    button.onclick = () => locate(value);
    return button;
  }
  function cell(parent, value) {
    const td = node('td');
    if (value?.id && value.type) td.append(ref(value));
    else td.textContent = display(value);
    parent.append(td);
  }
  function report(result) {
    const wrap = node('div'), table = node('table'), heading = node('tr');
    wrap.className = 'hbq-table';
    for (const col of result.columns) heading.append(node('th', col.name));
    if (locatable) heading.append(node('th', 'Sources'));
    table.createTHead().append(heading);
    const body = table.createTBody();
    result.rows.forEach((row, index) => {
      const tr = body.insertRow();
      for (const col of result.columns) cell(tr, row[col.name]);
      if (!locatable) return;
      const td = tr.insertCell(), sources = result.sources?.[index] || [];
      if (sources.length) {
        const details = node('details');
        details.append(node('summary', String(sources.length)));
        details.addEventListener('toggle', () => {
          if (details.open && details.children.length === 1)
            for (const source of sources) details.append(ref(source));
        });
        td.append(details);
      } else td.textContent = '—';
    });
    wrap.append(table);
    return wrap;
  }
  packet.results.forEach((result, index) => {
    const block = node('article'), heading = node('h3', 'Result ' + (index + 1) + ' · ' + result.type);
    block.dataset.type = result.type;
    block.append(heading);
    if (result.type === 'scalar') {
      block.append(node('output', display(result.value)), node('small', 'Scalar value · no diagram element'));
    } else if (result.type === 'path') {
      block.append(node('p', result.found ? result.hops + (result.hops === 1 ? ' hop' : ' hops') : 'No path found.'));
      const list = node('ol');
      result.objects.forEach((object, index) => {
        const li = node('li');
        if (index) {
          const link = result.links[index - 1];
          li.append(ref(link, link.name || link.id), document.createTextNode(' (' + link.direction + ') → '));
        }
        li.append(ref(object)); list.append(li);
      });
      if (list.childNodes.length) block.append(list);
    } else {
      const count = result.total, offset = result.offset;
      const entries = result.rows || result.items;
      block.append(node('p', count ? (offset + 1) + '–' + (offset + entries.length) + ' of ' + count : '0 results · empty ' + result.type));
      if (result.type === 'table') block.append(report(result));
      else if (entries.length) {
        const list = node('ul');
        for (const entry of entries) {
          const li = node('li');
          if (result.type === 'values') {
            li.append(document.createTextNode(Object.hasOwn(entry, 'value') ? display(entry.value) : entry.state));
            if (entry.source && locatable) li.append(' ', ref(entry.source, 'Source'));
          } else {
            li.append(ref(entry));
            if (Object.hasOwn(entry, 'value')) li.append(' · ' + display(entry.value));
          }
          list.append(li);
        }
        block.append(list);
      }
      if (count > size) {
        const pager = createPagination('result ' + (index + 1) + ' page', n => page(index, (n - 1) * size));
        pager.update(Math.floor(offset / size) + 1, Math.ceil(count / size));
        block.append(pager.element);
      }
    }
    container.append(block);
  });
  if (!packet.results.length) container.append(node('p', 'Bindings completed. Add QUERY to return a result.'));
}
