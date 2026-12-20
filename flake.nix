{
  description = "Parser tool: YouDo/Avito/JobLab sweep; stdlib Python, pylsp, ruff; apps + checks";

  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";

  outputs =
    { self, nixpkgs }:
    let
      systems = [
        "x86_64-linux"
        "aarch64-linux"
      ];
      forAll = nixpkgs.lib.genAttrs systems;
      scripts = {
        youdo-pipeline = "src/youdo/youdo_pipeline.py";
        youdo-triage = "src/youdo/parse_youdo.py";
        youdo-fetch = "src/youdo/fetch_youdo.py";
        avito-parse = "src/avito/parse_avito.py";
        joblab-parse = "src/joblab/parse_joblab.py";
        secrets-audit = "audit_secrets.py";
      };
    in
    {
      packages = forAll (
        system:
        let
          pkgs = nixpkgs.legacyPackages.${system};
          wrappers = nixpkgs.lib.mapAttrs (
            name: file:
            pkgs.writeShellScriptBin name ''
              exec ${pkgs.python3}/bin/python3 ${self}/${file} "$@"
            ''
          ) scripts;
        in
        wrappers // { default = wrappers.youdo-pipeline; }
      );

      apps = forAll (
        system:
        nixpkgs.lib.mapAttrs (name: pkg: {
          type = "app";
          program = "${pkg}/bin/${name}";
        }) self.packages.${system}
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
              pkgs.sqlite
              pkgs.ruff
            ];
            shellHook = ''
              echo "parser-tool: nix run .#youdo-pipeline -- --pages 3 --subs all --virtual true --out ../youdo-data"
              echo "             nix run .#secrets-audit -- .   |   nix flake check"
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
