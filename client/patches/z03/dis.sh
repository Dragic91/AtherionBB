#!/bin/bash
# usage: dis.sh <exe> <startVA> <stopVA>
objdump -d -M intel --start-address=$2 --stop-address=$3 "$1" | tail -n +7
