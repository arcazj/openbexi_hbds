// Maximum fraction of the projected class reserved for its object pager.
export const objectPagerSpace = {width: .91, height: .16};

// Keep both ends accessible and a three-page window around the current page.
function pageNumbers(page, count) {
  const start = Math.max(1, Math.min(page - 1, count - 2));
  const numbers = new Set([1]);
  for (let n = start; n <= Math.min(start + 2, count); n++) numbers.add(n);
  numbers.add(count);
  const items = [];
  let previous = 0;
  for (const n of numbers) {
    if (n - previous === 2) items.push(n - 1);
    if (n - previous > 2) items.push(null);
    items.push(n);
    previous = n;
  }
  return items;
}

export function createPagination(label, onPage) {
  const element = document.createElement('nav');
  element.className = 'hbds-pagination';
  element.setAttribute('aria-label', label + ' pagination');
  element.hidden = true;
  let current = 1, count = -1, focusKey = null;

  function button(text, description, key, destination) {
    const b = document.createElement('button');
    b.type = 'button';
    b.textContent = text;
    b.title = description;
    b.setAttribute('aria-label', description);
    b.dataset.control = key;
    b.onclick = () => {
      const target = destination();
      if (target === current || element.getAttribute('aria-busy') === 'true') return;
      focusKey = document.activeElement === b ? key : null;
      onPage(target);
    };
    return b;
  }
  const first = button('«', 'First ' + label, 'first', () => 1);
  const previous = button('‹', 'Previous ' + label, 'previous', () => current - 1);
  const next = button('›', 'Next ' + label, 'next', () => current + 1);
  const last = button('»', 'Last ' + label, 'last', () => count);
  const numbers = document.createElement('span');
  numbers.className = 'hbds-page-numbers';
  element.append(first, previous, numbers, next, last);
  function update(page, totalPages) {
    element.removeAttribute('aria-busy');
    const selected = Math.min(Math.max(1, page), Math.max(1, totalPages));
    if (current === selected && count === totalPages) return;
    current = selected;
    count = totalPages;
    element.hidden = count < 2;
    first.disabled = previous.disabled = current <= 1;
    last.disabled = next.disabled = current >= count;
    const buttons = [];
    if (count > 1) for (const n of pageNumbers(current, count)) {
      if (n === null) {
        const gap = document.createElement('span');
        gap.className = 'hbds-page-gap';
        gap.setAttribute('aria-hidden', 'true');
        gap.textContent = '…';
        buttons.push(gap);
      } else {
        const b = button(String(n), 'Page ' + n + ' of ' + count, 'page-' + n, () => n);
        if (n === current) b.setAttribute('aria-current', 'page');
        buttons.push(b);
      }
    }
    numbers.replaceChildren(...buttons);
    if (focusKey && !element.hidden && element.isConnected &&
        (element.contains(document.activeElement) || document.activeElement === document.body)) {
      const target = element.querySelector('[data-control="'+focusKey+'"]:enabled') || numbers.querySelector('[aria-current]');
      target?.focus({preventScroll:true});
    }
    focusKey = null;
  }
  update(1, 0);
  return {element, update, previous, next};
}
