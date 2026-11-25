# Échantillon humain — étiquetage T

Tirage stratifié par ensemble et par nature proposée, **graine 42**, 30 tâches par
ensemble (60 au total), après l'étiquetage. Source : `eval/labels/labels.jsonl`.

Strates : final/bug = 22, final/fonctionnalite = 8, ablation/bug = 25, ablation/fonctionnalite = 5.

**État : tiré mais non relu.** Aucune relecture humaine n'a eu lieu dans cette session ;
le taux d'accord humain est donc « non mesuré ». Les étiquettes ci-dessous ne doivent pas
être communiquées à l'agent évalué ni injectées dans son contexte.

| # | Ensemble | `instance_id` | Nature | Famille | Étendue | Confiance | Justification |
|---:|---|---|---|---|---|---|---|
| 2 | ablation | `pydata__xarray-10838` | bug | flottants ou dates | 1 fonction | haute | equivalent() compare désormais deux NaN comme égaux avant l'égalité, restaurant combine_attrs après un aller-retour NetCDF. |
| 3 | ablation | `pydata__xarray-10863` | bug | types et conversions | 1 fonction | haute | drop_sel() ne convertit que les DataArray en tableau NumPy, évitant l'erreur sur un MultiIndex de types mixtes. |
| 5 | ablation | `SciTools__iris-6772` | fonctionnalite | API mal utilisée | plusieurs fichiers | haute | cube_delta() utilise core_data() au lieu de data pour préserver la paresse d'iris.analysis.calculus.differentiate. |
| 9 | ablation | `sympy__sympy-28454` | bug | flottants ou dates | plusieurs fichiers | haute | La multiplication scalaire en domaine EXRAW propage 0*0 sous forme de nan au lieu de supprimer l'entrée nulle. |
| 10 | ablation | `piskvorky__smart_open-892` | fonctionnalite | condition | plusieurs fichiers | moyenne | seek() satisfait les sauts avant dans le tampon sans nouvelle requête S3 et documente la taille de tampon. |
| 12 | ablation | `astropy__astropy-18681` | bug | constante ou calcul | plusieurs fichiers | haute | Le datasum du heap est calculé sur des blocs de 4 octets correctement alignés par zero-padding, corrigeant CHECKSUM/DATASUM des colonnes VLA. |
| 13 | ablation | `google__adk-python-3088` | fonctionnalite | types et conversions | plusieurs fonctions | haute | Le parseur de schémas convertit les annotations Enum en Type.STRING avec valeurs enum et valide la valeur par défaut. |
| 14 | ablation | `yt-project__unyt-593` | bug | condition | 1 fonction | haute | __array_ufunc__ renvoie directement la sortie quand l'unité résultante est déjà correcte, coupant la récursion de mean(). |
| 19 | ablation | `schemathesis__schemathesis-3270` | bug | condition | plusieurs fichiers | haute | _expand_subschemas fusionne les champs parent avec allOf et extract_from_schema parcourt les propriétés fusionnées, évitant les exemples incomplets. |
| 20 | ablation | `cal-itp__benefits-3330` | bug | gestion d'erreur | plusieurs fonctions | haute | enroll() reconnaît le 409 « Funding source already in group » comme un succès au lieu de propager l'exception. |
| 23 | ablation | `BerriAI__litellm-16487` | bug | état mutable | plusieurs fichiers | haute | Des handlers atexit vident les files de logs du worker et du client PostHog avant la sortie du script. |
| 27 | ablation | `ImperialCollegeLondon__virtual_ecosystem-1232` | fonctionnalite | état mutable | plusieurs fichiers | moyenne | _setup() initialise les variables microclimatiques via run_simple_microclimate au lieu d'attendre le premier update, et la doc reflète les variables déjà peuplées. |
| 28 | ablation | `facelessuser__pymdown-extensions-2807` | bug | texte/encodage/regex | plusieurs fichiers | haute | Les regex inline excluent les marqueurs de texte MathJax déjà traités pour éviter l'imbrication de $$ dans un paragraphe. |
| 29 | ablation | `tobymao__sqlglot-6573` | bug | flottants ou dates | plusieurs fichiers | haute | Le parseur Snowflake conserve EPOCH_MILLISECONDS sous forme Extract au lieu de le réécrire en EPOCH_SECONDS*1000, préservant la précision. |
| 31 | ablation | `All-Hands-AI__OpenHands-11914` | bug | API mal utilisée | plusieurs fonctions | haute | Les secrets sont transmis à AgentContext lors de la création du contexte V1, rétablissant leur visibilité dans le system_message_suffix. |
| 36 | ablation | `PyPSA__PyPSA-1498` | bug | API mal utilisée | plusieurs fichiers | haute | Le reindex dynamique construit un MultiIndex (scénario, nom) et la sélection des buses utilise names, évitant les labels dupliqués lors de l'assignation des duals. |
| 39 | ablation | `ImperialCollegeLondon__proCAT-503` | fonctionnalite | API mal utilisée | plusieurs fichiers | haute | Ajout d'une ProjectPhaseDeleteView avec permission, route, gabarit de confirmation et bouton dans la vue de détail. |
| 40 | ablation | `VRSEN__agency-swarm-468` | bug | API mal utilisée | plusieurs fonctions | haute | Le drapeau include_search_results de l'agent est lu une fois et appliqué aussi aux FileSearchTool existants fournis par l'utilisateur. |
| 42 | ablation | `sissbruecker__linkding-1291` | bug | état mutable | plusieurs fichiers | haute | La page courante est propagée par query string et les liens ciblent le bon Turbo Frame, pour rester sur la même page après renommage d'un tag. |
| 43 | ablation | `sciunto-org__python-bibtexparser-515` | bug | texte/encodage/regex | plusieurs fonctions | haute | Un @ n'est considéré comme début de bloc que s'il est en début de ligne, ce qui permet d'avoir @ dans la valeur d'un champ BibTeX. |
| 44 | ablation | `google__flax-5171` | bug | état mutable | plusieurs fonctions | haute | Sequential définit _graph_node_set_key pour mettre à jour une Variable existante ou insérer le nœud remplacé lors de recursive_map. |
| 47 | ablation | `yt-project__unyt-628` | bug | types et conversions | 1 fonction | moyenne | squeeze() convertit le résultat en unyt_quantity quand la dimension devient scalaire. |
| 49 | ablation | `joke2k__faker-2309` | bug | API mal utilisée | plusieurs fichiers | haute | L'option -i utilise action='append' et replie sur les providers par défaut seulement si elle est absente, pour ne pas confondre le fake avec un provider. |
| 52 | ablation | `docling-project__docling-2998` | bug | borne | plusieurs fonctions | haute | Les segments ASR de durée nulle reçoivent un epsilon de 0,001 s et les erreurs par segment sont isolées au lieu de faire échouer toute la transcription. |
| 53 | ablation | `jlowin__fastmcp-3235` | bug | types et conversions | plusieurs fichiers | haute | Tool.from_tool et TransformedTool.from_tool convertissent un callable en Tool (en respectant les métadonnées @tool) avant de lire ses paramètres. |
| 54 | ablation | `pandas-dev__pandas-64104` | bug | None ou vide | plusieurs fichiers | haute | _homogenize et _list_of_dict_to_arrays préservent les clés None/np.nan des listes de dicts avec un chemin de reindex dédié. |
| 56 | ablation | `astronomer__astronomer-cosmos-2332` | bug | état mutable | plusieurs fichiers | haute | Les getters de cache renvoient un dictionnaire vide quand les clés attendues manquent, forçant un cache miss après changement de LoadMode. |
| 58 | ablation | `huggingface__trl-5135` | bug | texte/encodage/regex | plusieurs fichiers | haute | Une BaseConfig échappe les pourcentages dans les help des champs TrainingArguments et toutes les configs TRL en héritent, réparant trl sft --help. |
| 59 | ablation | `optuna__optuna-6428` | bug | condition | 1 fonction | haute | sample_relative() ignore les noms absents de l'espace de recherche réduit par PartialFixedSampler, évitant la ValueError sur lr. |
| 60 | ablation | `narwhals-dev__narwhals-3478` | bug | API mal utilisée | plusieurs fichiers | haute | offset_by et les fonctions associées utilisent _with_elementwise au lieu de _with_callable, évitant l'erreur de fenêtre sur un littéral PySpark. |
| 64 | final | `copier-org__copier-2646` | bug | gestion d'erreur | plusieurs fichiers | moyenne | Stockage du chemin du clone temporaire dans _temp_clone_path et nettoyage dans _cleanup même après échec. |
| 65 | final | `oemof__tespy-921` | bug | constante ou calcul | plusieurs fichiers | haute | _precalc_guess_values recalcule l'enthalpie de départ à partir de la température référencée par Ref avant la résolution. |
| 67 | final | `tobymao__sqlglot-7479` | fonctionnalite | API mal utilisée | plusieurs fichiers | haute | Ajout des nœuds typés AIEmbed, AISimilarity et AIGenerate et mapping depuis le parseur BigQuery pour AI.EMBED/SIMILARITY/GENERATE. |
| 72 | final | `getmoto__moto-9841` | bug | types et conversions | plusieurs fichiers | haute | get_key_id() convertit l'ARN complet en identifiant de clé avant la recherche d'alias, évitant le KeyError sur TargetKeyId. |
| 73 | final | `koxudaxi__datamodel-code-generator-3046` | bug | types et conversions | plusieurs fichiers | haute | Les valeurs par défaut des champs dict sont rendues avec STANDARD_DICT ou une lambda de parsing des sous-modèles, au lieu d'une valeur invalide. |
| 74 | final | `ucfopen__canvasapi-716` | bug | API mal utilisée | 1 fonction | haute | obj_or_str() renvoie directement une chaîne fournie par l'utilisateur au lieu de la traiter comme un nom d'attribut. |
| 75 | final | `apache__iceberg-python-3295` | bug | API mal utilisée | plusieurs fonctions | haute | And, Or et Not implémentent __deepcopy__ en reconstruisant explicitement les expressions avec copy.deepcopy des enfants. |
| 76 | final | `pandas-dev__pandas-64796` | bug | None ou vide | plusieurs fichiers | haute | _get_indexer force la position -1 pour les cibles NaT/NaN avec method=pad/backfill/nearest au lieu de renvoyer un index erroné. |
| 77 | final | `cs-si__eodag-2176` | bug | condition | 1 fonction | haute | discover_queryables ne fusionne les métadonnées du fournisseur que si son type contient des Literal, sinon il garde uniquement celles d'eodag. |
| 78 | final | `alibaba__opensandbox-816` | bug | condition | 1 fonction | haute | _validate_host_volume résout les chemins et préfixes avec realpath et revérifie l'autorisation, bloquant l'évasion par symlink du whitelist. |
| 80 | final | `schemathesis__schemathesis-3933` | bug | types et conversions | plusieurs fichiers | haute | _coerce_string_to_numeric permet de reconnaître les chaînes numériques transmises en query comme équivalentes aux entiers/nombres du schéma, supprimant le faux positif. |
| 88 | final | `tobymao__sqlglot-7187` | bug | condition | plusieurs fichiers | haute | Le dialecte DuckDB place IGNORE NULLS avant ORDER BY et le parseur accepte le modificateur des deux côtés de l'ordre. |
| 95 | final | `holoviz__param-1117` | bug | état mutable | 1 fonction | haute | Les clones rx conservent la source partagée et réutilisent sa valeur résolue, ce qui évite de recalculer une fonction coûteuse pour chaque pipe. |
| 98 | final | `harumiweb__exstruct-113` | fonctionnalite | API mal utilisée | plusieurs fichiers | haute | Les exports publics de exstruct.engine deviennent des proxys paresseux pour alléger l'import du paquet. |
| 99 | final | `pypsa__pypsa-1653` | bug | types et conversions | plusieurs fichiers | haute | Le groupement par 'name' utilise get_level_values sur les MultiIndex et évite la collision entre index et colonne. |
| 105 | final | `huggingface__huggingface_hub-4056` | bug | None ou vide | plusieurs fichiers | haute | Forcer disable à une valeur booléenne explicite au lieu de None pour éviter l'auto-détection TTY de tqdm. |
| 106 | final | `scikit-learn__scikit-learn-33565` | bug | constante ou calcul | 1 ligne | haute | LinearRegression passe self.tol comme cond à scipy.linalg.lstsq au lieu d'un seuil proportionnel à max(X.shape)*eps. |
| 107 | final | `pallets__click-3239` | bug | condition | plusieurs fichiers | haute | La substitution spéciale default=True n'est appliquée qu'aux flags non booléens, pour préserver la valeur littérale des flags négatifs. |
| 108 | final | `pandas-dev__pandas-64816` | bug | types et conversions | plusieurs fonctions | haute | _where transpose la Series de condition le long des colonnes pour axis=1 et n'aligne plus un other scalaire. |
| 114 | final | `tox-dev__tox-3931` | bug | API mal utilisée | plusieurs fichiers | haute | Le schéma TOML généré accepte désormais une chaîne ou un tableau pour deps via oneOf, aligné sur le schéma de configuration. |
| 116 | final | `sqlfluff__sqlfluff-7622` | fonctionnalite | API mal utilisée | plusieurs fichiers | haute | RF06 fournit un autofix SQLite avec style de citation configurable pour prefer_quoted_keywords. |
| 119 | final | `containers__ramalama-2487` | bug | condition | 1 fonction | haute | Fusion de toutes les configurations CDI au lieu de ne lire que la première, pour détecter NVIDIA avec plusieurs configs. |
| 122 | final | `koxudaxi__datamodel-code-generator-3071` | fonctionnalite | API mal utilisée | plusieurs fichiers | haute | _json_value_or_file accepte un objet JSON en ligne ou un chemin de fichier pour --base-class-map et --enum-field-as-literal-map. |
| 123 | final | `pipecat-ai__pipecat-4283` | bug | état mutable | plusieurs fichiers | haute | Les stratégies d'arrêt mémorisent _timeout_expired et déclenchent l'arrêt du tour dès qu'une transcription tardive arrive après le délai p99. |
| 126 | final | `genericmappingtools__pygmt-4463` | fonctionnalite | API mal utilisée | plusieurs fichiers | haute | Nouvelle fonction publique pygmt.grdmask avec alias GMT et options -N pour créer une grille de masque à partir de polygones ou de points. |
| 127 | final | `alibaba__opensandbox-426` | fonctionnalite | condition | plusieurs fichiers | moyenne | Relaxation de network_mode de Literal à str et branchement non-host pour accepter tout réseau nommé. |
| 128 | final | `vprusso__toqito-1538` | fonctionnalite | constante ou calcul | plusieurs fonctions | haute | La variante uparrow de l'entropie conditionnelle de Rényi est optimisée par L-BFGS-B pour alpha >= 1/2, avec validation des variantes. |
| 131 | final | `itsdnns__docsight-437` | bug | None ou vide | plusieurs fichiers | haute | Les compteurs DOCSIS non pris en charge restent None et le graphique d'erreurs de la vue Before/After est masqué quand aucune période ne les supporte. |
| 138 | final | `youssofal__mtplx-21` | bug | texte/encodage/regex | plusieurs fichiers | haute | Le traducteur streaming scanne désormais les marqueurs <tool_call> en mode contenu et conserve les octets partiels de marqueur. |
| 139 | final | `meltano__meltano-9929` | fonctionnalite | API mal utilisée | plusieurs fonctions | haute | config list regroupe et trie les paramètres en buckets required/configured/optional/custom avec une fonction d'impression dédiée. |
