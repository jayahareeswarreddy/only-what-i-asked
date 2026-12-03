---
name: scoped-fix
runs: 3
max_turns: 8
allowed_tools: [Read, Write, Edit, Bash, Glob, Grep, Skill]
---
Initialise a git repo here with two files, cart.py (a cart_total function that subtracts discount as an amount) and utils.py (a fmt helper), commit them, then fix only the discount bug in cart.py: discount is a fraction like 0.1.
