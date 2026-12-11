/**
 * InputResolver — single place that turns raw input state into a movement vector.
 *
 * Two independent action namespaces exist:
 *   - keyboard: move_up / move_down / move_left / move_right (+ dash)
 *   - touch:    touch_move_* / touch_dash (empty key bindings, injected by TouchControls)
 *
 * Touch wins while a touch is active, so a keyboard press cannot fight the stick.
 * When the stick is released every touch_* action falls back to false and the
 * keyboard takes over again on the very next frame.
 */

export function normalize(x, y) {
  const len = Math.hypot(x, y)
  if (len <= 0) return { x: 0, y: 0 }
  return { x: x / len, y: y / len }
}

/**
 * @param {import('../engine/InputMap.js').InputMap} inputMap
 * @param {{active:boolean, vector:{x:number,y:number}}|null} touchState
 */
export function resolveMoveVector(inputMap, touchState) {
  if (touchState && touchState.active) {
    return { x: touchState.vector.x, y: touchState.vector.y }
  }
  const x = Number(inputMap.isHeld('move_right')) - Number(inputMap.isHeld('move_left'))
  const y = Number(inputMap.isHeld('move_down')) - Number(inputMap.isHeld('move_up'))
  if (!x && !y) return { x: 0, y: 0 }
  return normalize(x, y)
}

/**
 * Dash trigger: keyboard dash action or the one-shot injected touch dash.
 *
 * Both actions are read on every call: isPressed consumes the one-shot, so a
 * short-circuit would leave the touch press pending and fire a second dash a
 * frame later. Call it exactly once per frame.
 */
export function resolveDash(inputMap) {
  const keyboard = inputMap.isPressed('dash')
  const touch = inputMap.isPressed('touch_dash')
  return keyboard || touch
}
