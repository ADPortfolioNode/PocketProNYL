import React, { act } from 'react';
import { createRoot } from 'react-dom/client';

// eslint-disable-next-line import/first
import ExpandableCard from './ExpandableCard';

global.IS_REACT_ACT_ENVIRONMENT = true;

function renderCard(props = {}) {
  const el = document.createElement('div');
  document.body.appendChild(el);
  const root = createRoot(el);
  const onToggle = jest.fn();
  const render = (nextProps = {}) => {
    act(() => {
      root.render(
        <ExpandableCard
          title="Model Training"
          cardKey="train"
          focusedCard={null}
          onToggle={onToggle}
          {...props}
          {...nextProps}
        >
          <p>Training body</p>
        </ExpandableCard>,
      );
    });
  };
  render();
  return { el, root, onToggle, render };
}

describe('<ExpandableCard />', () => {
  afterEach(() => {
    document.body.innerHTML = '';
  });

  it('minimized card shows only its header: body stays mounted but hidden', () => {
    const { el, root } = renderCard();
    expect(el.textContent).toContain('Model Training');
    const body = el.querySelector('.expandable-card-body');
    expect(body).not.toBeNull();
    expect(body.hidden).toBe(true);
    // Children stay mounted so panel state and polling survive minimization.
    expect(el.textContent).toContain('Training body');
    act(() => root.unmount());
  });

  it('maximized card shows its body', () => {
    const { el, root } = renderCard({ focusedCard: 'train' });
    const body = el.querySelector('.expandable-card-body');
    expect(body.hidden).toBe(false);
    expect(el.querySelector('.card-maximized')).not.toBeNull();
    act(() => root.unmount());
  });

  it('becoming active maximizes the card once, on the rising edge', () => {
    const { root, onToggle, render } = renderCard({ isActive: false });
    expect(onToggle).not.toHaveBeenCalled();

    render({ isActive: true });
    expect(onToggle).toHaveBeenCalledTimes(1);
    expect(onToggle).toHaveBeenCalledWith(true);

    // Still active but manually collapsed: the card must not fight the user.
    render({ isActive: true });
    expect(onToggle).toHaveBeenCalledTimes(1);

    // Next activation maximizes again.
    render({ isActive: false });
    render({ isActive: true });
    expect(onToggle).toHaveBeenCalledTimes(2);
    act(() => root.unmount());
  });

  it('header click toggles the card', () => {
    const { el, root, onToggle } = renderCard();
    const header = el.querySelector('.expandable-card-header');
    act(() => {
      header.dispatchEvent(new MouseEvent('click', { bubbles: true }));
    });
    expect(onToggle).toHaveBeenCalledWith(true);
    act(() => root.unmount());
  });

  it('card size control says Big or Half in plain words and switches', () => {
    const onWidthChange = jest.fn();
    const { el, root } = renderCard({ widthSize: 'big', onWidthChange });
    const btn = el.querySelector('.card-width-toggle');
    expect(btn).not.toBeNull();
    expect(btn.textContent).toContain('Card size: Big');
    act(() => {
      btn.dispatchEvent(new MouseEvent('click', { bubbles: true }));
    });
    expect(onWidthChange).toHaveBeenCalledWith('half');
    act(() => root.unmount());
  });
});
