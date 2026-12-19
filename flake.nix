{
  description = "Parser tool: YouDo/Avito/JobLab sweep, stdlib Python + pylsp, без uv/poetry";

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
      devShells = forAll (
        system:
        let
          pkgs = nixpkgs.legacyPackages.${system};
        in
        {
          default = pkgs.mkShell {
            packages = [
              pkgs.python3
              (pkgs.python3.withPackages (
                ps:
                with ps;
                [
                  python-lsp-server
                ]
                ++ python-lsp-server.optional-dependencies.all
              ))
              pkgs.sqlite
            ];
            shellHook = ''
              echo "parser-tool ready (stdlib only, pylsp on PATH)."
              echo "Запуск из корня проекта:"
              echo "  python3 tools/parsers/youdo_pipeline.py --pages 3 --subs all --virtual true"
              echo "  python3 tools/parsers/youdo_pipeline.py --parse-only youdo/raw --map-subs"
              echo "  sqlite3 youdo/db.sqlite 'select sub_name, verdict, count(*) from tasks group by 1,2'"
              echo "Emacs: M-x eglot в python-буфере (pylsp найдётся в PATH)."
            '';
          };
        }
      );
    };
}
