-- Run only as a test client with Neovim 0.11 or newer.
local binary, compiler, file = vim.env.BURHAN_LSP, vim.env.BURHAN_COMPILER, vim.env.BURHAN_TEST_FILE
assert(binary and compiler and file, "set BURHAN_LSP, BURHAN_COMPILER and BURHAN_TEST_FILE")
vim.cmd("edit " .. vim.fn.fnameescape(file))
local buf = vim.api.nvim_get_current_buf()
vim.bo[buf].filetype = "burhan"
local id = vim.lsp.start({
  name = "burhan-native",
  cmd = {binary, "--stdio", "--compiler", compiler},
  root_dir = vim.fn.fnamemodify(file,":h"),
}, {bufnr = buf})
assert(id, "native LSP did not start")
assert(vim.wait(15000, function() return #vim.diagnostic.get(buf) == 1 end, 50), "no real editor diagnostic")
local d = vim.diagnostic.get(buf)[1]
assert(d.lnum == 0 and d.message:find("توقعت",1,true), vim.inspect(d))
print("Neovim received diagnostic: " .. d.message)
vim.api.nvim_buf_set_lines(buf,0,-1,false,{'اطبع "ع🙂"'})
assert(vim.wait(15000, function() return #vim.diagnostic.get(buf) == 0 end,50), "diagnostic did not clear")
print("Neovim cleared diagnostic after edit")
local client = vim.lsp.get_client_by_id(id)
if client then client:stop(false) end
vim.wait(3000,function() return vim.lsp.get_client_by_id(id) == nil end,50)
vim.cmd("qa!")
