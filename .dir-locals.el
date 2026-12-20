(
 (python-ts-mode
  .
  ((eglot-workspace-configuration
    .
    ((:pylsp)
     .
     (:plugins
      (:pyflakes
       (:enabled t)
       :pycodestyle
       (:maxLineLength 80)
       :mccabe
       (:enabled t)
       :jedi_completion
       (:include_params t)
       :jedi
       (:enabled t)
       :jedi_hover
       (:enabled t)
       :jedi_symbols
       (:enabled t
        :all_scopes t)
       :jedi_definition
       (:enabled t
        :follow_builtin_definitions t
        :follow_builtin_imports t
        :follow_imports t)
       :pydocstyle
       (:convention "pep257"))))))))
