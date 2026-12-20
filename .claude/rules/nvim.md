---
paths: home/common/.config/nvim/**
---

- An occasional action gets a named `:Command`, not a leader chord. Keymaps are only for frequent actions; buffer-local ones go in the ftplugin.
- Every `<leader>` mapping that acts reports with `vim.notify`, unless its effect is already visible.
