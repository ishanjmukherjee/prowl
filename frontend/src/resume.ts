// Lets React go on drawing in a page that Firefox kept in memory, for Back.
//
// React does its work on a message it sends itself, and sends no other until
// that one has come. Firefox drops the messages on their way as it puts a page
// away, so a page left at such a moment, as when an answer has just come, would
// draw nothing more once it is back. The message is therefore sent again then.
// React ignores one it isn't waiting for.
//
// React makes its channel as it loads, so this is imported before it.
const Channel = window.MessageChannel

window.MessageChannel = class extends Channel {
  constructor() {
    super()
    window.addEventListener('pageshow', (e) => {
      if (e.persisted) this.port2.postMessage(null)
    })
  }
}
