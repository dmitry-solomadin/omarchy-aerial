import QtQuick
import QtQuick.Effects
import QtMultimedia
import qs.Commons
import qs.Commons as Commons

// Aerial clips behind the password field. This is decoration: it is loaded by URL
// so that a missing video module, or anything else wrong in here, leaves the lock
// on its wallpaper with authentication untouched. Nothing here reads a password.
Item {
  id: player

  property var clips: []
  property bool playing: false
  property int startIndex: 0
  property string clockFormat: "off"
  property bool captionsOn: true

  // The lock only hides its password field while this is true. The changeover between
  // clips counts, or the field and wallpaper would flash up on each one. Anything longer
  // than that keeps the field on screen, so it can't be left hidden by a stalled player.
  readonly property bool decoding: media.hasVideo && media.playbackState === MediaPlayer.PlayingState && media.position > 0
  property bool started: false
  readonly property bool showing: started && playing
  onDecodingChanged: if (decoding) started = true
  Timer {
    interval: 4000
    running: player.playing && !player.decoding
    onTriggered: player.started = false
  }
  signal gaveUp()

  property int index: 0
  property int failures: 0
  readonly property var current: clips.length > 0 ? clips[index % clips.length] : null

  // Reads clips directly: this runs from onClipsChanged, before anything derived
  // from clips, like current, has caught up.
  function playCurrent() {
    if (clips.length === 0) {
      started = false
      media.stop()
      media.source = ""
      return
    }
    media.source = Util.fileUrl(clips[index % clips.length].path)
    if (playing) media.play()
  }
  function advance() {
    if (clips.length === 1) {
      media.position = 0
      if (playing) media.play()
      return
    }
    index = (index + 1) % clips.length
    playCurrent()
  }

  // The view's bindings can arrive in any order, so this can come after the clips.
  onStartIndexChanged: {
    if (started || clips.length === 0) return
    index = startIndex % clips.length
    playCurrent()
  }
  onClipsChanged: {
    failures = 0
    index = clips.length > 0 ? startIndex % clips.length : 0
    playCurrent()
  }
  onPlayingChanged: {
    if (playing) media.play()
    else media.pause()
  }

  Rectangle {
    anchors.fill: parent
    color: "black"
    opacity: player.showing ? 1 : 0
    Behavior on opacity { NumberAnimation { duration: Style.duration(250); easing.type: Easing.OutCubic } }
  }

  MediaPlayer {
    id: media
    videoOutput: output
    onMediaStatusChanged: {
      if (mediaStatus === MediaPlayer.EndOfMedia) player.advance()
      else if (mediaStatus === MediaPlayer.BufferedMedia) player.failures = 0
    }
    onErrorOccurred: function(error, errorString) {
      console.warn("aerial lock: cannot play clip: " + errorString)
      player.failures += 1
      if (player.failures >= player.clips.length) {
        player.started = false
        player.gaveUp()
      } else {
        player.advance()
      }
    }
  }

  VideoOutput {
    id: output
    anchors.fill: parent
    fillMode: VideoOutput.PreserveAspectCrop
    // A dip to black between clips, as the screensaver does.
    opacity: player.showing && media.duration - media.position > 1200 ? 1 : 0
    Behavior on opacity { NumberAnimation { duration: 1000; easing.type: Easing.InOutQuad } }
  }

  property date now: new Date()
  Timer {
    interval: 1000
    repeat: true
    running: player.playing && player.clockFormat !== "off"
    triggeredOnStart: true
    onTriggered: player.now = new Date()
  }

  // To Qt, "h" only means 12-hour beside an AM/PM marker, and this clock has none.
  readonly property string clockText: {
    var locale = Qt.locale(Commons.I18n.formatLocale)
    if (clockFormat === "24h") return locale.toString(now, "HH:mm")
    return Commons.I18n.formatNumber(now.getHours() % 12 || 12) + ":" + locale.toString(now, "mm")
  }

  readonly property string captionText: {
    if (!player.captionsOn || !player.current) return ""
    var seconds = media.position / 1000
    var text = ""
    var points = player.current.pois || []
    for (var i = 0; i < points.length; i++) {
      if (points[i].time <= seconds) text = points[i].text
      else break
    }
    return text
  }

  // White over a soft shadow, like the screensaver's overlay.
  Column {
    anchors.left: parent.left
    anchors.bottom: parent.bottom
    anchors.leftMargin: Math.round(parent.height * 0.05)
    anchors.bottomMargin: Math.round(parent.height * 0.05)
    spacing: Math.round(parent.height * 0.008)
    visible: player.showing
    layer.enabled: true
    layer.effect: MultiEffect {
      shadowEnabled: true
      shadowColor: Qt.rgba(0, 0, 0, 0.7)
      shadowBlur: 1.0
      shadowVerticalOffset: 2
    }

    Text {
      textFormat: Text.PlainText
      visible: player.clockFormat !== "off"
      text: player.clockText
      color: "white"
      font.family: Style.font.family
      font.pixelSize: Math.round(player.height * 0.078)
      font.weight: Font.Light
    }
    Text {
      textFormat: Text.PlainText
      visible: text !== ""
      text: player.captionText
      color: "white"
      opacity: 0.9
      font.family: Style.font.family
      font.pixelSize: Math.round(player.height * 0.0195)
    }
  }
}
