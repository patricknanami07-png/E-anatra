# -*- coding: utf-8 -*-
"""Scénario de chaque vidéo : (scène, {n° d'élément: "libellé|sous-texte"}, [(n° d'élément, "Titre court: phrase d'explication")]).

Scènes et leurs éléments (voir make_lesson_videos.py) :
  form     0,1,2 champs · 3 zone de texte · 4 bouton
  profile  0 photo · 1 titre · 2 présentation · 3 compétences (séparées par des virgules) · 4 étoiles · 5 bouton
  listing  0 recherche · 1,2,3 cartes · 4 bouton
  chat     0 message reçu · 1 message envoyé · 2 message reçu · 3 champ de saisie · 4 bouton envoyer
  chart    0..4 barres (valeur 0-100 après |) · 5,6 cartes d'information
  doc      0 titre · 1,2,3 paragraphes · 4 bouton
  flow     0..5 étapes (flèches entre les étapes)
  calc     0..3 lignes · 4 total
  settings 0,1,2 lignes · 3 bouton · 4 carte d'état
"""

STEPS = {
    # ---------- Initiation à l'informatique ----------
    "Les éléments d'un ordinateur": ("listing", {0: "Fikarohana|Ny ao anaty ordinateur", 1: "Écran|Fampisehoana", 2: "Clavier & souris|Fampidirana baiko", 3: "Unité centrale|Ny saina", 4: "Stockage"}, [
        (1, "Écran: Ny écran no mampiseho izay ataon'ny solosaina."),
        (2, "Clavier & souris: Ireto no ampiasaina hanomezana baiko."),
        (3, "Unité centrale: Ny saina izay mikajy sy mandefa ny programa."),
        (4, "Stockage: Eo no tehiriziny ny rakitra na dia vonoina aza.")]),
    "Allumer, utiliser et éteindre correctement": ("flow", {0: "Mampifandray|Herinaratra / batterie", 1: "Tsindrio|Bokotra fandefasana", 2: "Miandrasa|Écran fandraisana", 3: "Midira|Ny session-nao", 4: "Mampiasa|Programa", 5: "Arotsaka|Démarrer › Arrêter"}, [
        (0, "Herinaratra: Hamarino fa mifandray na feno ny batterie."),
        (1, "Alefaso: Tsindrio indray mandeha ny bokotra fandefasana."),
        (3, "Midira: Fidio ny session-nao rehefa miseho ny écran fandraisana."),
        (5, "Arotsaho tsara: Démarrer › Arrêter, fa aza esorina ny herinaratra.")]),
    "Organiser ses fichiers et dossiers": ("listing", {0: "Karohy|Recherche", 1: "Travail|Dossier", 2: "Photos|Dossier", 3: "Études|Dossier", 4: "Dossier vaovao"}, [
        (4, "Dossier vaovao: Clic droit › Nouveau › Dossier mba hamoronana vata."),
        (1, "Anarana mazava: Omeo anarana mazava ny dossier, ohatra Travail."),
        (2, "Alaivo ao: Ataovy ao anaty dossier mifanaraka aminy ny rakitra."),
        (0, "Karohy: Ampiasao ny fikarohana raha tsy hitanao ny rakitra.")]),
    "Naviguer sur Internet et se protéger": ("form", {0: "Karohy|ohatra: fianarana solosaina", 1: "Teny miafina|●●●●●●●●●●●●", 2: "Fanamarinana roa dingana|Mavitrika", 3: "Fampitandremana|Aza mizara kaody", 4: "Tehirizo"}, [
        (0, "Karohy: Soraty ny teny fototra ao amin'ny navigateur."),
        (1, "Teny miafina: Lava (12+) ary samihafa isaky ny kaonty."),
        (2, "Fiarovana: Ampiasao ny fanamarinana roa dingana (2FA)."),
        (3, "Mitandrema: Aza manindry rohy mampiahiahy na mizara kaody.")]),
    # ---------- Démarrer comme freelance ----------
    "Freelance : avantages et réalités": ("chart", {0: "Fahafahana|85", 1: "Fidiram-bola|55", 2: "Fotoana|70", 3: "Fitantanana|90", 4: "Fanamafisana|60", 5: "Tombony|Mifidy ny mpanjifa", 6: "Fitandremana|Vola fiarovana"}, [
        (0, "Fahafahana: Mifidy ny fotoana sy ny mpanjifa ianao."),
        (1, "Fidiram-bola: Mety tsy tapaka ary mitombo araka ny traikefa."),
        (3, "Fitantanana: Ianao no mikarakara ny asa, ny mpanjifa ary ny faktiora."),
        (6, "Mitandrema: Manomàna vola fiarovana ho an'ny volana tsy misy asa.")]),
    "Choisir et formuler son offre": ("doc", {0: "Ny tolotrao", 1: "Mpanjifa|Iza no ampiananao?", 2: "Vokatra|Inona no azony?", 3: "Serivisy|Inona no ataonao?", 4: "Tehirizo"}, [
        (0, "Lohateny: Soraty amin'ny fehezanteny iray ny tolotrao."),
        (1, "Mpanjifa: Lazao mazava iza no ampiananao."),
        (2, "Vokatra: Lazao ny vokatra azony."),
        (3, "Serivisy: Lazao ny serivisy ataonao."),
        (4, "Fitsapana: Vakio mafy; mazava ve izany ao anatin'ny 10 segondra?")]),
    "Créer un profil et un portfolio": ("profile", {0: "Sary", 1: "Mpandika teny FR-EN", 2: "Manampy ny orinasa kely hanana lahatsoratra tsy misy diso.", 3: "Fandikana,Fanitsiana,Saisie", 4: "Fanamarihana|5.0", 5: "Alefa"}, [
        (0, "Sary: Mametraha sary mazava sy matihanina."),
        (1, "Lohateny: Lazao mazava ny asa ataonao."),
        (2, "Famaritana: Mifantoha amin'ny tombony ho an'ny mpanjifa."),
        (3, "Fahaizana: Ampio ny teny fototra mifandray amin'ny asanao."),
        (5, "Portfolio: Ampio santionany 2-3 mampiseho ny kalitaonao.")]),
    "Prospecter et fixer ses prix": ("chat", {0: "Salama! Manolotra fandikana lahatsoratra aho.", 1: "Mahaliana! Firy ny vidiny?", 2: "Hamarino ny habetsahana sy ny fotoana.", 3: "Soraty ny hafatra|Ny vidiny dia 20 000 Ar", 4: "Alefa"}, [
        (0, "Hafatra fohy: Lazao izay atolotrao sy ny tombony."),
        (1, "Valiny: Valio haingana ny fanontaniana."),
        (3, "Vidiny: Soraty mazava ny vidiny sy ny fotoana."),
        (4, "Alefaso: Raiso an-tsoratra ny fifanarahana alohan'ny hanombohana.")]),
    # ---------- Introduction à l'importation ----------
    "Les étapes d'une importation": ("flow", {0: "Misafidy vokatra", 1: "Mitady mpamatsy", 2: "Manamarina", 3: "Mifampiraharaha", 4: "Mitaterina", 5: "Douane"}, [
        (0, "Vokatra: Misafidiha vokatra ilain'ny tsena."),
        (1, "Mpamatsy: Mampitahà mpamatsy telo farafahakeliny."),
        (3, "Fifampiraharahana: Jereo ny vidiny, ny MOQ ary ny fotoana."),
        (4, "Fitaterana: Misafidiha ny lalana (an-dranomasina na an-habakabaka)."),
        (5, "Douane: Hamarino ny fepetra sy ny hetra alohan'ny hividianana.")]),
    "Choisir un produit et un fournisseur": ("listing", {0: "Karohy mpamatsy|Vokatra", 1: "Mpamatsy A|Vidiny 2 000", 2: "Mpamatsy B|Vidiny 1 800", 3: "Mpamatsy C|Vidiny 2 200", 4: "Angataho santionany"}, [
        (0, "Fikarohana: Mitadiava mpamatsy mifanaraka amin'ny vokatra."),
        (1, "Mampitaha: Jereo ny vidiny, ny MOQ, ny fotoana ary ny kalitao."),
        (2, "Fanamarinana: Jereo ny hevitry ny mpividy hafa."),
        (4, "Santionany: Angataho santionany alohan'ny baiko lehibe.")]),
    "Calculer le coût de revient": ("calc", {0: "Vidin'ny vokatra|1 000 000", 1: "Fitaterana|250 000", 2: "Hetra & douane|100 000", 3: "Frais hafa|50 000", 4: "Vidiny rehetra|1 400 000 Ar"}, [
        (0, "Vokatra: Atombohy amin'ny vidin'ny entana."),
        (1, "Fitaterana: Ampio ny vidin'ny fitaterana iraisam-pirenena."),
        (2, "Hetra: Ampio ny hetra sy ny frais douane."),
        (3, "Frais hafa: Aza adino ny sazy sy ny fitaterana an-toerana."),
        (4, "Total: Zarao amin'ny isan'ny vokatra hahitana ny vidiny isaky ny iray.")]),
    "Prix de vente et marge": ("calc", {0: "Coût de revient|2 800 Ar", 1: "Prix de vente|4 200 Ar", 2: "Marge|1 400 Ar", 3: "Taux de marge|50 %", 4: "Vokatra|Marge 50 %"}, [
        (0, "Revient: Fantaro ny vidiny rehetra isaky ny iray."),
        (1, "Prix de vente: Ataovy mifanaraka amin'ny tsena."),
        (2, "Marge: Prix de vente − coût de revient."),
        (3, "Taux de marge: Marge ÷ coût de revient × 100."),
        (4, "Fitandremana: Tsarovy ny entana tsy lafo sy ny fandaniana hafa.")]),
    # ---------- Réussir en télétravail ----------
    "Créer son espace et sa routine": ("flow", {0: "Toerana mangina", 1: "Seza & latabatra", 2: "Jiro tsara", 3: "Internet matanjaka", 4: "Fandaharam-potoana", 5: "Fialan-tsasatra"}, [
        (0, "Toerana: Misafidiha toerana mangina."),
        (1, "Seza & latabatra: Hanamaivana ny vatana."),
        (3, "Internet: Manomàna safidy hafa raha tapaka."),
        (4, "Fandaharam-potoana: Fidio ny ora hanombohana sy hamarana."),
        (5, "Fialan-tsasatra: Mitsahà fohy tsy tapaka.")]),
    "Gérer son temps et ses priorités": ("doc", {0: "Lisitry ny asa", 1: "Zava-dehibe sy maika|Atao aloha", 2: "Zava-dehibe|Alamino ny fotoana", 3: "Asa kely|Atambaro", 4: "Vita"}, [
        (0, "Lisitra: Soraty ny asa rehetra."),
        (1, "Zava-dehibe sy maika: Atao aloha izy ireo."),
        (2, "Zava-dehibe: Alamino ny fotoana mazava ho azy."),
        (3, "Asa kely: Atambaro ho iray.")]),
    "Bien communiquer à distance": ("chat", {0: "Salama, ho vitako ny rakitra alakamisy.", 1: "Eny, misaotra! Azafady ampio ny format PDF.", 2: "Eny, hamarinina ny tolotra.", 3: "Soraty|Hamarinina alakamisy 17 ora", 4: "Alefa"}, [
        (0, "Fanamarinana: Lazao mazava ny fotoana."),
        (1, "Fandraisana: Raiso ny fangatahana vaovao."),
        (3, "Fepetra: Soraty mazava izay hatao sy rahoviana."),
        (4, "Aza adino: Mampahafantara aloha raha misy fahatarana.")]),
    "Repérer les offres frauduleuses": ("doc", {0: "Famantarana mampitandrina", 1: "Mangataka vola mialoha|Mpamitaka", 2: "Vola be, ezaka kely|Mpamitaka", 3: "Fifandraisana tsy ofisialy|Mpamitaka", 4: "Tsy mety"}, [
        (1, "Vola mialoha: Tsy mangataka vola ny asa marina."),
        (2, "Fidiram-bola be loatra: Mitandrema amin'ny teny tsy misy ezaka."),
        (3, "Fifandraisana: Hamarino ny orinasa sy ny sehatra ofisialy."),
        (4, "Raha misy fisalasalana: Aza mamoaka teny miafina na kaody.")]),
    # ---------- Trading ----------
    "Qu'est-ce que le trading ?": ("chart", {0: "Alatsinainy|40", 1: "Talata|55", 2: "Alarobia|48", 3: "Alakamisy|70", 4: "Zoma|62", 5: "Hividy|Long", 6: "Hivarotra|Short"}, [
        (0, "Vidiny: Miova isan'andro ny vidin'ny entana."),
        (3, "Mitombo: Mividy (long) raha miandry ny fiakarana."),
        (6, "Short: Mivarotra raha miandry ny fihenam-bidy."),
        (2, "Loza: Mety ho very ny vola, aza mampiasa vola ilaina.")]),
    "Lire un graphique en chandeliers": ("chart", {0: "Chandelier|50", 1: "Corps|65", 2: "Mèche|40", 3: "Support|30", 4: "Résistance|85", 5: "Haut|Vidiny avo", 6: "Bas|Vidiny ambany"}, [
        (0, "Chandelier: Mampiseho ny vidiny nandritra ny fotoana iray."),
        (1, "Corps: Mampiseho ny fiantombohana sy ny fiafaran'ny vidiny."),
        (3, "Support: Ambany izay matetika mijanona ny vidiny."),
        (4, "Résistance: Ambony izay matetika mijanona ny vidiny.")]),
    "La règle du risque par position": ("calc", {0: "Vola ananao|1 000", 1: "Risque (1 %)|10", 2: "Stop-loss|20 points", 3: "Habe position|Voakajy", 4: "Fitsipika|Tsy mihoatra ny 1-2 %"}, [
        (0, "Capital: Fantaro ny vola manontolo."),
        (1, "Risque: Fidio ny isan-jato azo very (1-2 %)."),
        (2, "Stop-loss: Apetraho alohan'ny hidirana."),
        (3, "Habe: Kajio ny habe araka ny loza."),
        (4, "Tsarovy: Mampihena fa tsy manafoana ny loza.")]),
    "S'entraîner sur compte démo et rester discipliné": ("form", {0: "Compte démo|Vola virtoaly", 1: "Antony hidirana|Support nosoka", 2: "Stop-loss|20 points", 3: "Lesona nianarana|Tsy nanaja ny fitsipika", 4: "Tehirizo"}, [
        (0, "Compte démo: Mampiasà vola virtoaly aloha."),
        (1, "Antony: Soraty ny antony ao amin'ny gazety."),
        (2, "Stop-loss: Apetraho foana alohan'ny hidirana."),
        (3, "Lesona: Soraty ny nianarana tamin'ny asa tsirairay."),
        (4, "Tehirizo: Jereo isaky ny faran'ny herinandro ny gazety.")]),
    # ---------- Online Business Academy ----------
    "APERÇU - CRÉATION PROFIL FIVERR": ("profile", {0: "Sary", 1: "Mpandika teny", 2: "Mamolavola lahatsoratra mazava sy tsy misy diso.", 3: "Fandikana,Fanitsiana,Saisie", 4: "Fanamarihana|5.0", 5: "Mamoaka"}, [
        (0, "Sary: Mametraha sary mazava."),
        (1, "Lohateny: Soraty ny asa ataonao."),
        (2, "Famaritana: Lazao ny tombony ho an'ny mpanjifa."),
        (3, "Fahaizana: Ampio ny teny fototra."),
        (5, "Mamoaka: Hamarino ny mombamomba anao, avy eo mamoròna ny gig voalohany.")]),
    "APERÇU 2 - UPWORK": ("listing", {0: "Karohy asa|Teny fototra", 1: "Asa 1|Vidiny raikitra", 2: "Asa 2|Isan'ora", 3: "Asa 3|Tetikasa lava", 4: "Alefaso ny proposal"}, [
        (0, "Karohy: Mitadiava asa mifanaraka aminao."),
        (1, "Jereo: Vakio tsara ny famaritana sy ny mpanjifa."),
        (4, "Proposal: Soraty tolotra mifanaraka amin'ilay asa."),
        (2, "Connects: Mampiasà azy amim-pahendrena.")]),
    "REMARQUE": ("doc", {0: "Fanamarihana ilaina", 1: "Fepetra miova|Hamarino foana", 2: "Tsy misy antoka|Ny fidiram-bola", 3: "Aza mandoa vola|Mialoha", 4: "Takatra"}, [
        (1, "Fepetra: Miova ny fitsipiky ny sehatra."),
        (2, "Antoka: Tsy misy fidiram-bola voatokana."),
        (3, "Fitandremana: Aza mandoa vola mialoha."),
        (4, "Takatra: Mandroso amin'ny lesona manaraka.")]),
    "0.1 Bienvenue & feuille de route": ("flow", {0: "Fototra|Toe-tsaina", 1: "ComeUp", 2: "Fiverr", 3: "Upwork", 4: "Prospection", 5: "Fandoavam-bola"}, [
        (0, "Fototra: Manomboka amin'ny toe-tsaina sy ny fahaizana."),
        (1, "Sehatra: ComeUp, Fiverr ary Upwork."),
        (4, "Mpanjifa: Mitady mivantana ivelan'ny sehatra."),
        (5, "Vola: Mandray sy mamerina vola any Madagasikara.")]),
    "0.2 Le Mindset du Freelance rentable": ("chart", {0: "Faharetana|80", 1: "Fianarana|70", 2: "Fitandremana|60", 3: "Mpanjifa|90", 4: "Fanatsarana|75", 5: "Tanjona|3 volana", 6: "Fitsipika|Mandroso foana"}, [
        (0, "Faharetana: Mety haharitra ny mpanjifa voalohany."),
        (1, "Fianarana: Mianara foana araka ny tsena."),
        (3, "Mpanjifa: Mifantoha amin'ny vahaolana omenao azy."),
        (5, "Tanjona: Soraty ny tanjona ho an'ny 3 volana.")]),
    "0.3 Choisir sa compétence monétisable": ("listing", {0: "Ny fahaizako|Lisitra", 1: "Manoratra|Mitaky", 2: "Mandika teny|Mitaky", 3: "Saisie|Mitaky", 4: "Misafidy iray"}, [
        (0, "Lisitra: Soraty ny zavatra azonao atao."),
        (1, "Fangatahana: Jereo raha misy mpanjifa mitady izany."),
        (3, "Fifaninanana: Jereo ny isan'ny mpanolotra mitovy."),
        (4, "Safidy: Misafidiha fahaizana iray hanombohana.")]),
    "0.4 Vendre des micro-services en 2027": ("form", {0: "Lohateny|Fandikana 500 teny", 1: "Vidiny|20 000 Ar", 2: "Fotoana|2 andro", 3: "Famaritana|Ny ao anatiny sy ny fetra", 4: "Mamoaka"}, [
        (0, "Lohateny: Mazava sy mifantoka amin'ny vokatra."),
        (1, "Vidiny: Raikitra, na misy dingana Basic / Standard / Premium."),
        (2, "Fotoana: Fotoana fanaterana mazava."),
        (3, "Famaritana: Lazao ny ao anatiny sy ny fetra."),
        (4, "Mamoaka: Alefaso ny tolotra.")]),
    "0.4 Les travaux en ligne prometteurs en 2027": ("listing", {0: "Sehatra asa|Karohy", 1: "Fanoratana|Lahatsoratra", 2: "Famolavolana|Logo, poster", 3: "Fanampiana|Virtoaly", 4: "Hitady"}, [
        (0, "Sehatra: Jereo ny sehatra mivelatra."),
        (1, "Fanoratana & fandikana: Misy fangatahana lehibe."),
        (2, "Famolavolana: Mitaky fahaizana sary."),
        (3, "Fanampiana virtoaly: Fitantanana mailaka sy saisie."),
        (4, "Safidy: Fidio ny mifanaraka amin'ny fahaizanao.")]),
    "1.1 Comprendre le fonctionnement de ComeUp": ("flow", {0: "Mamorona service", 1: "Mamoaka", 2: "Mpanjifa mikaroka", 3: "Baiko", 4: "Fanaterana", 5: "Vola azo"}, [
        (0, "Service: Mamorona tolotra misy vidiny sy fotoana."),
        (2, "Mpanjifa: Mikaroka sy mijery ny tolotrao."),
        (3, "Baiko: Mandefa baiko ny mpanjifa."),
        (4, "Fanaterana: Alefaso ny asa vita."),
        (5, "Vola: Alefa aminao araka ny fepetran'ny sehatra.")]),
    "1.2 Création & validation du profil vendeur": ("profile", {0: "Sary", 1: "Mpivarotra amin'ny teny frantsay", 2: "Manampy ny orinasa amin'ny votoatiny madio.", 3: "Fanoratana,Fandikana,Fanitsiana", 4: "Fanamarihana|5.0", 5: "Alefa"}, [
        (0, "Sary: Mazava sy matihanina."),
        (1, "Lohateny: Lazao ny asanao."),
        (2, "Famaritana: Frantsay madio, mifantoka amin'ny tombony."),
        (3, "Fahaizana: Ampio ny teny fototra."),
        (5, "Fanamarinana: Alefaso ny taratasy ilaina ho an'ny fankatoavana.")]),
    "1.4 Créer une vignette de service captivante": ("listing", {0: "Canva / Figma|Fitaovana", 1: "Lohateny lehibe|Mifanindry", 2: "Sary mazava|Tsy flou", 3: "Vokatra|Hita mazava", 4: "Mamoaka"}, [
        (1, "Lahatsoratra: Fohy, lehibe ary mazava."),
        (2, "Sary: Mampiasà sary mazava, tsy flou."),
        (3, "Vokatra: Asehoy izay ho azon'ny mpanjifa."),
        (4, "Fitsapana: Andramo endrika telo ary tadiavo ny tsara indrindra.")]),
    "1.5 Décrocher ses 3 premières commandes": ("flow", {0: "Service maromaro", 1: "Vidiny mety", 2: "Valiny haingana", 3: "Baiko 1", 4: "Baiko 2", 5: "Baiko 3"}, [
        (0, "Service maromaro: Mamoaka tolotra mifandray amin'ny fahaizanao."),
        (1, "Vidiny: Manomboha amin'ny vidiny mety."),
        (2, "Valiny haingana: Valio haingana ny hafatra."),
        (3, "Baiko voalohany: Tano ny fotoana nampanantenaina."),
        (5, "Fanamarihana: Angataho amim-pahalalam-pomba.")]),
    "2.1 Fonctionnement de l'algorithme Fiverr": ("chart", {0: "Teny fototra|80", 1: "Valiny haingana|70", 2: "Naoty|90", 3: "Fotoana|75", 4: "Baiko vita|60", 5: "Fifandraisana|Teny fikarohana", 6: "Kalitao|Fanamarihana"}, [
        (0, "Teny fototra: Ampiasao ao amin'ny lohateny sy famaritana."),
        (1, "Valiny haingana: Valio haingana ny mpanjifa."),
        (2, "Naoty: Mikarakara ny fanamarihana tsara."),
        (3, "Fotoana: Tano ny fotoana fanaterana."),
        (4, "Baiko vita: Mampitombo ny fahatokisana.")]),
    "2.2 Configuration du profil vendeur optimisé": ("profile", {0: "Sary", 1: "Mpandika teny FR / EN", 2: "Manampy ny orinasa kely hanana lahatsoratra mazava.", 3: "Frantsay,Anglisy,Fanitsiana", 4: "Fanamarihana|5.0", 5: "Tehirizo"}, [
        (0, "Sary: Mazava, tarehy mivoaka."),
        (1, "Lohateny: Mazava sy mifantoka."),
        (2, "Bio: Fohy ary mifantoka amin'ny tombony ho an'ny mpanjifa."),
        (3, "Fiteny & fahaizana: Ampio izay azonao ampiasaina."),
        (5, "Tehirizo: Hamarino ny fampahalalana rehetra.")]),
    "2.4 Optimiser sa miniature et vidéo de présentation": ("listing", {0: "Gig|Tolotrao", 1: "Miniature|Mazava", 2: "Horonan-tsary|30-90 s", 3: "Feo|Madio", 4: "Mampiakatra"}, [
        (1, "Miniature: Mifantoka amin'ny vokatra, tsy misy lahatsoratra be loatra."),
        (2, "Horonan-tsary: Fohy, 30 ka hatramin'ny 90 segondra."),
        (3, "Feo: Madio, tsy misy tabataba."),
        (4, "Mampiakatra: Hamarino ny endrika sy ny habe takiana.")]),
    "3.1 Présentation d'Upwork & système de Connects": ("flow", {0: "Mpanjifa mamoaka asa", 1: "Mijery asa", 2: "Proposal + Connects", 3: "Fifanarahana", 4: "Asa", 5: "Fandoavana"}, [
        (0, "Asa: Ny mpanjifa no mamoaka ny fangatahana."),
        (2, "Proposal: Alefaso miaraka amin'ny Connects."),
        (3, "Fifanarahana: Vidiny raikitra na isan'ora."),
        (4, "Asa: Manatanteraha ary tano ny fifandraisana."),
        (5, "Fandoavana: Araka ny fifanarahana.")]),
    "3.2 Construire un profil attractif et compétitif": ("profile", {0: "Sary", 1: "Mpandika teny | Fanitsiana", 2: "Mamaha ny olan'ny mpanjifa amin'ny asa madio.", 3: "Fandikana,Fanitsiana,Saisie", 4: "Portfolio|Asa vita", 5: "Tehirizo"}, [
        (1, "Lohateny: Lazao mazava ny asanao."),
        (2, "Famaritana: Olana voavaha, fomba fiasa, vokatra."),
        (3, "Fahaizana: Safidio ireo ilain'ny mpanjifa."),
        (4, "Portfolio: Asehoy ny asa efa vita."),
        (5, "Tarif: Mifanaraka amin'ny fahaizanao sy ny tsena.")]),
    "3.3 Filtrer les clients sérieux, éviter les arnaques": ("doc", {0: "Mpanjifa marina?", 1: "Fandoavam-bola voamarina|Famantarana tsara", 2: "Famaritana mazava|Famantarana tsara", 3: "Mangataka vola mialoha|Mampitandrina", 4: "Tsy mety"}, [
        (1, "Famantarana tsara: Fandoavam-bola voamarina."),
        (2, "Famaritana: Mazava sy feno."),
        (3, "Famantarana ratsy: Mangataka vola mialoha."),
        (4, "Fiarovana: Mijanona ao amin'ny sehatra ny resaka rehetra.")]),
    "3.4 Cover Letter : proposition gagnante": ("doc", {0: "Cover letter", 1: "Fiantombohana|Mifandray amin'ny asa", 2: "Vahaolana|Ny hanampiako anao", 3: "Porofo|Ohatra asa nataoko", 4: "Alefa"}, [
        (1, "Fiantombohana: Asehoy fa novakinao ny fangatahana."),
        (2, "Vahaolana: Lazao fohy ny fomba hanampiananao."),
        (3, "Porofo: Ohatra asa mitovy."),
        (4, "Alefaso: Vakio indray ny tsipelina alohan'ny handefasana.")]),
    "4.1 Pourquoi prospecter hors plateformes": ("chart", {0: "Sehatra|40", 1: "Mivantana|70", 2: "Fifandraisana|60", 3: "Vidiny|80", 4: "Fahaleovan-tena|90", 5: "Fotoana|Mila faharetana", 6: "Tandremo|Fepetra sehatra"}, [
        (0, "Sehatra: Aza miankina amin'ny sehatra iray."),
        (1, "Mivantana: Mifandray amin'ny mpanjifa."),
        (3, "Vidiny: Afaka manapa-kevitra tsara kokoa."),
        (6, "Tandremo: Jereo ny fitsipiky ny sehatra.")]),
    "4.2 Optimiser son profil LinkedIn en parallèle": ("profile", {0: "Sary", 1: "Manampy orinasa hahazo votoatiny", 2: "Vahaolana sy vokatra azonao omena.", 3: "Votoatiny,Fandikana,Sosialy", 4: "Fanamarihana|5.0", 5: "Mizara"}, [
        (0, "Sary: Matihanina sy mazava."),
        (1, "Lohateny: Lazao izay ampianao iza."),
        (2, "À propos: Vahaolana sy vokatra."),
        (3, "Fahaizana: Ampio ny teny fototra."),
        (5, "Mizara: Mamoaka torohevitra fohy isan-kerinandro.")]),
    "4.3 Trouver ses clients sur LinkedIn": ("listing", {0: "Karohy olona|Sivana", 1: "Mpanjifa A|Orinasa kely", 2: "Mpanjifa B|Mpandraharaha", 3: "Mpanjifa C|Fikambanana", 4: "Mifandray"}, [
        (0, "Fikarohana: Mampiasà sivana araka ny sehatra."),
        (1, "Profil: Vakio alohan'ny hifandray."),
        (4, "Fangatahana: Alefaso miaraka amin'ny hafatra fohy."),
        (2, "Kalitao: Aleo ny kalitao toy izay ny habetsahana.")]),
    "4.4 Scripts de prospection à froid (DM & Email)": ("chat", {0: "Salama Rakoto, hitako ny pejinareo vaovao.", 1: "Mahaliana. Inona no atolotrao?", 2: "Manampy amin'ny votoatiny aho.", 3: "Soraty|Ho tianao ve ny santionany?", 4: "Alefa"}, [
        (0, "Fanombohana: Lazao ny antony nifandraisanao."),
        (1, "Olana: Lazao izay nahitanao azy."),
        (3, "Fangatahana kely: Manontania zavatra tsotra."),
        (4, "Alefaso: Fohy, manaja ary tsy manery.")]),
    "4.5 Relances stratégiques & closing": ("flow", {0: "Hafatra voalohany", 1: "Miandry 3-5 andro", 2: "Relance 1", 3: "Relance 2", 4: "Fifanarahana", 5: "Closing"}, [
        (1, "Miandry: Aza maika loatra."),
        (2, "Relance 1: Mitondra zavatra vaovao."),
        (3, "Relance 2: Farany, tsy mihoatra ny 2-3."),
        (4, "Fifanarahana: Soraty ny asa, ny fotoana, ny vidiny."),
        (5, "Closing: Raiso ny fanekena an-tsoratra.")]),
    "5.1 Cadrer le brief et l'onboarding client": ("form", {0: "Tanjona|Vokatra tiana", 1: "Fotoana farany|Daty", 2: "Teti-bola|Vola azo laniana", 3: "Fanazavana hafa|Ohatra, zavatra tsy tiana", 4: "Alefa"}, [
        (0, "Tanjona: Fantaro ny vokatra tiana."),
        (1, "Fotoana: Fantaro ny daty farany."),
        (2, "Teti-bola: Marihina mialoha."),
        (3, "Fanazavana: Angataho ohatra sy ny zavatra tsy tiana."),
        (4, "Famintinana: Alefaso ho fanamafisana.")]),
    "5.2 Livrer impeccablement & obtenir 5 étoiles": ("profile", {0: "Asa", 1: "Asa vita", 2: "Misaotra tompoko! Tena tsara ny asa.", 3: "Fotoana,Kalitao,Fifandraisana", 4: "5 kintana|5.0", 5: "Angataho"}, [
        (0, "Hamarino: Jereo indroa alohan'ny handefasana."),
        (1, "Alefa: Mandefa tsara fotoana."),
        (3, "Fahafaham-po: Tano ny fotoana, ny kalitao, ny fifandraisana."),
        (5, "Angataho: Angataho amim-pahalalam-pomba ny fanamarihana.")]),
    "5.3 Transformer un client en contrat mensuel": ("settings", {0: "Asa voalohany|Vita", 1: "Tolotra isam-bolana|Soso-kevitra", 2: "Fifanarahana|Soratana", 3: "Atolory", 4: "Fidiram-bola|Azo ambara"}, [
        (0, "Asa vita: Mankasitraka ny mpanjifa."),
        (1, "Tolotra isam-bolana: Soraty ny ao anatiny sy ny vidiny."),
        (2, "Fifanarahana: Soraty an-tsoratra."),
        (3, "Atolory: Manolora fanohizana."),
        (4, "Vokatra: Fidiram-bola azo ambara mialoha kokoa.")]),
    "5.4 Gérer les litiges avec professionnalisme": ("chat", {0: "Tsy afa-po aho amin'ny asa.", 1: "Miala tsiny. Inona no tsy mety?", 2: "Ny endrika. Azafady ovay.", 3: "Soraty|Hohitsiko anio hariva", 4: "Alefa"}, [
        (0, "Mihaino: Vakio tsara ny hafatra."),
        (1, "Mamintina: Hamarino ny olana."),
        (3, "Vahaolana: Manolora fanitsiana na vahaolana."),
        (4, "Soraty: Raiso an-tsoratra ny zava-nifanarahana.")]),
    "6.1 Encaisser depuis Madagascar : les options": ("listing", {0: "Fomba fandraisam-bola|Safidy", 1: "Kaonty an-tserasera|PayPal / Payoneer", 2: "Banky|Virement", 3: "Mobile money|MVola, Orange, Airtel", 4: "Hampitaha"}, [
        (0, "Safidy: Hamarino ny fomba ekena."),
        (1, "Kaonty an-tserasera: Mifandray amin'ny sehatra."),
        (2, "Banky: Tsara ho an'ny vola lehibe."),
        (3, "Mobile money: Mora ho an'ny vola kely."),
        (4, "Tandremo: Jereo ny sazy, ny fetra ary ny fotoana.")]),
    "6.2 Créer et configurer son compte PayPal / Payoneer": ("form", {0: "Mailaka|anaranao@mail.com", 1: "Teny miafina|●●●●●●●●●●●●", 2: "Anarana|Araka ny taratasy ofisialy", 3: "Fanamarinana|CIN / Pasipaoro", 4: "Mamorona"}, [
        (0, "Mailaka: Mampiasà mailaka maharitra."),
        (1, "Teny miafina: Lava sy tsy mitovy amin'ny hafa."),
        (2, "Anarana: Mitovy amin'ny taratasy ofisialy."),
        (3, "Fanamarinana: Ampidiro ny taratasy ilaina."),
        (4, "2FA: Alefaso ny fanamarinana roa dingana.")]),
    "6.3 Lier Upwork, Fiverr et ComeUp à PayPal / Payoneer": ("settings", {0: "ComeUp|Tsy mifandray", 1: "Fiverr|Tsy mifandray", 2: "Upwork|Tsy mifandray", 3: "Ampifandray", 4: "Fanamarinana|Vita"}, [
        (0, "ComeUp: Paramètres › Fandoavam-bola."),
        (1, "Fiverr: Safidio ny fomba fakana vola."),
        (2, "Upwork: Ampifandraiso ny kaonty."),
        (3, "Ampifandray: Arahy ny toromarika."),
        (4, "Fitsapana: Andramo vola kely voalohany.")]),
    "6.4 Rapatrier son argent : banque & Mobile Money": ("flow", {0: "Vola ao amin'ny kaonty", 1: "Famindrana", 2: "Banky", 3: "Mobile money", 4: "Ariary", 5: "Porofo"}, [
        (0, "Vola: Jereo ny vola azo."),
        (1, "Famindrana: Fantaro ny sazy."),
        (2, "Banky: Fotoana lavitra kokoa."),
        (3, "Mobile money: Jereo ny fetra isan'andro."),
        (4, "Ariary: Jereo ny taha fanovana."),
        (5, "Porofo: Tehirizo ny reçu.")]),
    "6.5 Conseils de gestion financière": ("calc", {0: "Fidiram-bola|1 000 000", 1: "Filàna|600 000", 2: "Fitehirizana|200 000", 3: "Hetra & fitaovana|100 000", 4: "Vola velabelarina|100 000 Ar"}, [
        (0, "Fidiram-bola: Soraty isam-bolana."),
        (1, "Filàna: Ampahany ho an'ny fiainana."),
        (2, "Fitehirizana: Manana vola fiarovana."),
        (3, "Hetra sy fitaovana: Aza adino."),
        (4, "Famintinana: Jereo ny vola velabelarina.")]),
    "Templates de Cover Letters": ("doc", {0: "Cover letter", 1: "Salama [Anarana]|Mifandray amin'ny asa", 2: "Ny hanampiako anao|3 dingana", 3: "Porofo|Asa mitovy", 4: "Adikao"}, [
        (0, "Lohateny: Soloy ny [Anarana]."),
        (1, "Fanombohana: Ampifanaraho amin'ny asa."),
        (2, "Vahaolana: Lisitra fohy."),
        (3, "Porofo: Ampio ohatra."),
        (4, "Adikao: Apetraho ao amin'ny proposal.")]),
    "Modèles de scripts de prospection": ("chat", {0: "Salama [Anarana], hitako ny asanao.", 1: "[Manampy aho amin'ny vahaolana]", 2: "Misaotra. Alefaso ny santionany.", 3: "Soraty|Ho tianao ve ny santionany?", 4: "Alefa"}, [
        (0, "DM: Hafatra fohy sy manetry tena."),
        (1, "Vahaolana: Lazao ny tombony."),
        (3, "Fangatahana: Santionany kely."),
        (4, "Relance: Aorian'ny 3 andro raha tsy mamaly.")]),
    "Modèles de devis, factures et contrats": ("doc", {0: "Devis", 1: "Asa|Famaritana sy fotoana", 2: "Vidiny|Rehetra sy hetra", 3: "Fandoavana|50 % mialoha", 4: "Alefa"}, [
        (0, "Devis: Soraty ny mpanjifa sy ny daty."),
        (1, "Asa: Famaritana mazava sy fotoana."),
        (2, "Vidiny: Rehetra sy ny hetra raha misy."),
        (3, "Fandoavana: Fepetra mazava."),
        (4, "Faktiora: Laharana tokana sy daty.")]),
    "Boîte à outils gratuits": ("listing", {0: "Fitaovana|Karohy", 1: "Canva|Famolavolana", 2: "Trello|Fitantanana asa", 3: "Google Sheets|Vola", 4: "Hanokatra"}, [
        (1, "Canva: Sary, vignette, poster."),
        (2, "Trello: Fitantanana asa sy fotoana."),
        (3, "Google Sheets: Fandaharana fidiram-bola."),
        (0, "Hamarino: Mety miova ny fepetra maimaim-poana.")]),
}
