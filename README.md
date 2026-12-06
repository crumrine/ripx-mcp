# RipX MCP

A small, local, read-only MCP bridge for **RipX DAW PRO**. It reports the current Rip's name, tempo, start and end times, and bar count. It does not split audio, export files, or edit projects. RipX and its RipScript must be running on the same computer as the MCP server.

## Setup

1. In RipX DAW PRO, open **Panels → RipScripts**. Use the panel's create-script control, choose **Blank**, and name it `RipX MCP`.
2. In the RipScript Editor, replace the generated code with the contents of [`ripscript/run.py`](ripscript/run.py), save, and run it with Command-R on macOS (Ctrl-R on Windows). Run it again each time you restart RipX. Stop the script in the editor when finished.
3. Install Python 3.10+ and this package, for example `python -m pip install .` from this directory.
4. Configure your MCP client with a stdio server command of `ripx-mcp` (use its full path if the client cannot find it). For Codex, add:

   ```toml
   [mcp_servers.ripx]
   command = "/absolute/path/to/ripx-mcp"
   ```

Call `ripx_status`. A fresh response has `connected: true` and `rip` is null if no Rip is displayed. A missing or older-than-10-second snapshot reports disconnected. The script runs inside RipX; starting the MCP server alone does not start RipX or the script.

The bridge writes the current Rip name and metadata to `~/.ripx-mcp/status.json` on the same computer. It does not send audio or metadata over the network, but local software and your MCP client can read that file. Remove the folder when you no longer need it. The initial version was tested on macOS with RipX DAW PRO 9.0.0; other platforms and versions are untested.

Not affiliated with Hit'n'Mix.
