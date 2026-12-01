#!/usr/bin/env bash
# Commande de build Render : bash build.sh
set -o errexit
pip install -r requirements.txt
flask --app wsgi db upgrade
flask --app wsgi seed-roles
flask --app wsgi seed-catalog