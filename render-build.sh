#!/bin/sh
set -eu
pip install -r backend/requirements.txt
cd frontend
npm ci --include=dev
case "$DASHBOARD_MODE" in
  public) npm run build:demo ;;
  github) npm run build:github ;;
  *) exit 1 ;;
esac
