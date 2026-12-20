{
  description = "job-search parsers: единая точка входа src/main.py; stdlib Python + curl";

  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";

  outputs =
    { self, nixpkgs }:
    let
      systems = [
        "x86_64-linux"
        "aarch64-linux"
      ];
      forAll = nixpkgs.lib.genAttrs systems;
    in
    {
      packages = forAll (
        system:
        let
          pkgs = nixpkgs.legacyPackages.${system};
          job-search = pkgs.writeShellScriptBin "job-search" ''
            export PATH=${nixpkgs.lib.makeBinPath [ pkgs.curl pkgs.sqlite ]}:$PATH
            exec ${pkgs.python3}/bin/python3 ${self}/src/main.py "$@"
          '';
        in
        {
          default = job-search;
          inherit job-search;
        }
      );

      apps = forAll (
        system:
        {
          default = {
            type = "app";
            program = "${self.packages.${system}.job-search}/bin/job-search";
          };
          job-search = {
            type = "app";
            program = "${self.packages.${system}.job-search}/bin/job-search";
          };
        }
      );

      devShells = forAll (
        system:
        let
          pkgs = nixpkgs.legacyPackages.${system};
        in
        {
          default = pkgs.mkShell {
            packages = [
              (pkgs.python3.withPackages (
                ps:
                with ps;
                [
                  python-lsp-server
                ]
                ++ python-lsp-server.optional-dependencies.all
              ))
              pkgs.curl
              pkgs.sqlite
              pkgs.ruff
            ];
            shellHook = ''
              echo "job-search: nix run . -- daily --session src/youdo/youdo_session.json --out-root ../youdo-data"
              echo "            nix run . -- youdo --map-subs --out ../youdo-data   |   nix flake check"
            '';
          };
        }
      );

      checks = forAll (
        system:
        let
          pkgs = nixpkgs.legacyPackages.${system};
        in
        {
          ruff = pkgs.runCommand "ruff-lint" { nativeBuildInputs = [ pkgs.ruff ]; } ''
            ruff check ${self} --select E,F,W --ignore E501
            touch $out
          '';
        }
      );

      formatter = forAll (system: nixpkgs.legacyPackages.${system}.nixfmt-rfc-style);
    };
}
