# Installing without Homebrew

Homebrew is the recommended install (see the [README](../README.md#install)). These are the
alternatives. Both need macOS with Python 3.9+; the Command Line Tools `python3` is enough
(`xcode-select --install`).

## With curl

```sh
curl -fsSL https://raw.githubusercontent.com/ruslanbes/vole/main/install.sh | sh
```

This installs the current `main` branch, not a tagged release:

- the package to `~/.local/share/vole/`;
- the `vole` command to `~/.local/bin/` (add that directory to your `PATH` if needed);
- zsh completion to `~/.zsh/completions/_vole`.

Run it again at any time to update. Do not run it with `sudo`.

To enable zsh completion, add this to `~/.zshrc` if it is not there yet:

```sh
fpath=($HOME/.zsh/completions $fpath)
autoload -Uz compinit && compinit
```

## From a clone

```sh
git clone https://github.com/ruslanbes/vole.git
cd vole
```

Then either:

- `./install.sh` installs from the checkout, to the same places as the curl install; or
- run it without installing: `bin/vole` or `python3 -m vole`.

For zsh completion without installing, symlink `completions/_vole` into `~/.zsh/completions/`,
or add the repo's `completions/` directory to `fpath`.

## Switching install method

Your data in `~/.config/vole/` is not affected. If autoscan is on, run `vole autoscan on` with
the new `vole` so the scheduled scans use it; `vole autoscan` warns until you do.
