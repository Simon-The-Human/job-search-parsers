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
        flru-rss = "src/flru/rss_fetch.py";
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
          daily-collect = pkgs.writeShellScriptBin "daily-collect" ''
            d=../youdo-data/daily-$(date +%F)
            mkdir -p "$d"
            ${pkgs.python3}/bin/python3 ${self}/src/flru/rss_fetch.py \
              --out "$d/flru.md" --db ../youdo-data/flru_seen.sqlite
            ${pkgs.python3}/bin/python3 ${self}/src/youdo/youdo_pipeline.py \
              --session src/youdo/youdo_session.json --pages 3 --subs all \
              --virtual true --sleep 1 --out "$d/youdo"
            echo "bundle: $d"
          '';
        in
        wrappers // {
          default = wrappers.youdo-pipeline;
          inherit daily-collect;
        }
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
