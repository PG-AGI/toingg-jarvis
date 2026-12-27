#!/bin/sh
# Launched by Terminal so the CLI can accept a key or Ctrl+C.
exec "$(dirname "$0")/../MacOS/Jarvis" --terminal
