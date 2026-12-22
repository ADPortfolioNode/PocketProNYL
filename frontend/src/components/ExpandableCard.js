import React, { useEffect, useRef } from 'react';
import SimpleIcon from './SimpleIcon';

/**
 * ExpandableCard — one card maximized at a time in the dashboard grid.
 *
 * Only the focused card shows its body; every other card collapses to
 * its header (title, status badge, toggle) so the active workflow is
 * the one thing on screen at full size. The body stays mounted while
 * minimized (hidden, not unmounted) so panels keep their state and
 * polling — e.g. ingestion progress still completes while its card
 * is collapsed.
 *
 * When a card's workflow becomes active it maximizes itself once, on
 * the rising edge of `isActive`. Collapsing it by hand during the run
 * is respected until the workflow next becomes active.
 */
function formatMetadataValue(value) {
  if (value === 0) return '0';
  if (value == null) return '—';
  const text = String(value).trim();
  return text || '—';
}

export default function ExpandableCard({
  title,
  subtitle = '',
  icon = null,
  steps = [],
  children,
  metadata = {},
  statusBadge,
  isActive = false,
  cardKey = null,
  focusedCard = null,
  onToggle,
  widthSize = null,
  onWidthChange = null,
  className = '',
  neonBorder = false,
  alwaysExpanded = false,
}) {
  const expanded = alwaysExpanded || (Boolean(cardKey) && focusedCard === cardKey);
  const wasActiveRef = useRef(false);

  useEffect(() => {
    const becameActive = isActive && !wasActiveRef.current;
    wasActiveRef.current = isActive;
    if (becameActive && cardKey && !expanded) {
      onToggle?.(true);
    }
  }, [isActive, cardKey, expanded, onToggle]);

  const handleToggle = () => {
    onToggle?.(!expanded);
  };

  const handleHeaderKeyDown = (event) => {
    if (event.key === 'Enter' || event.key === ' ') {
      event.preventDefault();
      handleToggle();
    }
  };

  const isMinimized = !expanded;

  const cardClasses = [
    'card',
    'p-3',
    'mb-3',
    isMinimized ? '' : 'h-100',
    'shadow-lg',
    'expandable-card',
    'focus-card',
    neonBorder ? 'border-neon' : '',
    expanded ? 'card-selected card-maximized is-focused' : 'is-minimized',
    className,
  ].filter(Boolean).join(' ');

  const headerClasses = expanded ? 'bg-primary text-white' : '';

  return (
    <div className={cardClasses}>
      <div
        className={`card-header expandable-card-header ${headerClasses} ${expanded ? 'is-expanded' : ''}`}
        onClick={handleToggle}
        onKeyDown={handleHeaderKeyDown}
        role="button"
        tabIndex={0}
        aria-expanded={expanded}
      >
        <div className="expandable-card-heading">
          {icon && <SimpleIcon name={icon} />}
          <div>
            <h5 className={`${neonBorder ? 'text-neon' : ''} mb-0`}>
              {title}
            </h5>
            {subtitle && <div className="expandable-card-subtitle">{subtitle}</div>}
          </div>
        </div>
        <div className="expandable-card-actions">
          {statusBadge && <span>{statusBadge}</span>}
          {isActive && (
            <span className="badge bg-warning text-dark">
              Working
            </span>
          )}
          {onWidthChange && (
            <button
              type="button"
              className="btn btn-sm btn-outline-secondary card-width-toggle"
              onClick={(e) => {
                e.stopPropagation();
                onWidthChange(widthSize === 'big' ? 'half' : 'big');
              }}
              aria-label={`Card size for ${title}: ${widthSize === 'big' ? 'Big' : 'Half'}. Tap to make it ${widthSize === 'big' ? 'half width' : 'full width'}`}
              title="Make this card big or half width"
            >
              ⤢ Card size: {widthSize === 'big' ? 'Big' : 'Half'}
            </button>
          )}
          <button
            type="button"
            className="btn btn-sm btn-outline-secondary"
            onClick={(e) => {
              e.stopPropagation();
              handleToggle();
            }}
            aria-label={expanded ? `Close ${title}` : `Open ${title}`}
          >
            {expanded ? '▼' : '▶'}
          </button>
        </div>
      </div>

      <div className="card-body expandable-card-body" hidden={isMinimized}>
          {expanded && steps.length > 0 && (
            <ol className="workflow-steps" aria-label={`Steps: ${title}`}>
              {steps.map((step, i) => (
                <li key={i}><span className="workflow-step-num">{i + 1}</span>{step}</li>
              ))}
            </ol>
          )}
          {expanded && Object.keys(metadata).length > 0 && (
            <div className="expandable-metadata mb-3">
              <h6 className="mb-2">Details</h6>
              <div className="expandable-metadata-grid">
                {Object.entries(metadata).map(([key, value]) => (
                  <div key={key} className="expandable-metadata-row">
                    <span className="expandable-metadata-key">{key}:</span>
                    <span className="expandable-metadata-value">
                      {formatMetadataValue(value)}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}

          {children}
        </div>
    </div>
  );
}
