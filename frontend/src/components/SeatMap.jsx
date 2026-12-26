import { Fragment, useMemo } from 'react'

/**
 * Renders the seats returned by GET /api/movies/{id}/seats/.
 * Rows and an aisle are derived from the data (no hardcoded seat numbers).
 */
export default function SeatMap({ seats, selectedIds, onToggle, disabled = false, maxSeats = 6 }) {
  const rows = useMemo(() => {
    const grouped = new Map()
    for (const seat of seats) {
      if (!grouped.has(seat.row)) grouped.set(seat.row, [])
      grouped.get(seat.row).push(seat)
    }
    for (const rowSeats of grouped.values()) {
      rowSeats.sort((a, b) => a.number - b.number)
    }
    return [...grouped.entries()]
  }, [seats])

  const selectedSet = useMemo(() => new Set(selectedIds), [selectedIds])
  const limitReached = selectedIds.length >= maxSeats

  return (
    <div className="seatmap">
      <div className="seatmap__screen-wrap" aria-hidden="true">
        <div className="seatmap__screen" />
        <span className="seatmap__screen-label">SCREEN THIS WAY</span>
      </div>

      <div className="seatmap__scroll">
        <div className="seatmap__rows">
          {rows.map(([row, rowSeats]) => {
            const aisleAfter = Math.ceil(rowSeats.length / 2) - 1
            return (
              <div className="seatmap__row" key={row}>
                <span className="seatmap__row-label" aria-hidden="true">
                  {row}
                </span>
                <div className="seatmap__row-seats">
                  {rowSeats.map((seat, index) => {
                    const selected = selectedSet.has(seat.id)
                    const booked = seat.status === 'booked'
                    const state = booked ? 'booked' : selected ? 'selected' : 'available'
                    const blockedByLimit = !booked && !selected && limitReached
                    return (
                      <Fragment key={seat.id}>
                        <button
                          type="button"
                          className={`seat seat--${state}${disabled ? ' seat--disabled' : ''}${blockedByLimit ? ' seat--limit' : ''}`}
                          disabled={disabled || booked}
                          aria-pressed={selected}
                          aria-label={`Seat ${seat.seat_number}, ${state}${blockedByLimit ? ', limit reached' : ''}`}
                          title={
                            booked
                              ? `${seat.seat_number} · Already booked`
                              : blockedByLimit
                                ? `${seat.seat_number} · Limit of ${maxSeats} seats reached`
                                : `${seat.seat_number} · ${selected ? 'Selected (click to remove)' : 'Available'}`
                          }
                          onClick={() => onToggle(seat)}
                        >
                          <span className="seat__number">{seat.number}</span>
                        </button>
                        {index === aisleAfter && index < rowSeats.length - 1 ? (
                          <span className="seatmap__aisle" aria-hidden="true" />
                        ) : null}
                      </Fragment>
                    )
                  })}
                </div>
                <span className="seatmap__row-label seatmap__row-label--right" aria-hidden="true">
                  {row}
                </span>
              </div>
            )
          })}
        </div>
      </div>

      <div className="seatmap__legend" aria-label="Seat legend">
        <span className="legend-item">
          <span className="legend-seat legend-seat--available" /> Available
        </span>
        <span className="legend-item">
          <span className="legend-seat legend-seat--selected" /> Selected
        </span>
        <span className="legend-item">
          <span className="legend-seat legend-seat--booked" /> Booked
        </span>
      </div>
    </div>
  )
}
