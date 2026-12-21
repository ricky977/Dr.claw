# OpenIM Channel Plugin (Dr.Claw)

Outbound WebSocket channel plugin for connecting `DrClawAgent` (QwenPaw 2.3.0) with `DrClawApp` via OpenIM Server (`openim-sdk-core`), requiring zero public webhooks.

- Inbound: `contentType` `101–106` (text, image, sound, video, file, `@text`) and `110` (`current_patient`, `ward_round_voice`).
- Outbound: text, media (image/file/sound/video), and custom `110` cards (`920` Tool Guard approval, `921` tool call, `922` tool result, `923` thinking).
- Group chat: `require_mention`, `share_session_in_group`, and `sessionType=3` super-group outbound routing.
