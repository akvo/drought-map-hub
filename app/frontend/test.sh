#!/bin/sh
yarn
yarn lint
yarn prettier
sh leak-gate.sh
yarn test
