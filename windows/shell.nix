# Tools to build the Windows version on Linux: nix-shell windows/shell.nix --run windows/build.sh
{ pkgs ? import <nixpkgs> { } }:
pkgs.mkShell {
  packages = [
    pkgs.curl pkgs.unzip pkgs.zip pkgs.nsis pkgs.imagemagick
    (pkgs.python3.withPackages (ps: [ ps.pip ]))
    pkgs.pkgsCross.mingwW64.buildPackages.gcc
  ];
}
