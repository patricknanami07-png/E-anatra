"""Crée la formation « Online Business Academy » (freelance), contenu des leçons en malagasy.

Idempotent : si le slug existe déjà, rien n'est modifié.
Lancé au démarrage si SEED_DEMO_COURSES=1 (voir entrypoint.sh). Modifiable ensuite depuis /admin/.
"""
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from accounts.models import Role, User
from courses.models import Category, Chapter, Course, CourseStatus, Lesson, LessonType, Level, Module

SLUG = "online-business-academy"

# (titre du module, titre du chapitre, [(titre de la leçon, minutes, contenu)])
MODULES = [
    ("APERÇU & REMARQUE", "Aperçu", [
        ("APERÇU - CRÉATION PROFIL FIVERR", 6, """# Topimaso: famoronana profil Fiverr

Ity lesona ity dia topimaso fohy ny dingana rehetra amin'ny famoronana profil Fiverr. Ho hitanao amin'ny antsipiriany ao amin'ny Module 2 ny tsirairay.

## Dingana lehibe

1. Mamorona kaonty (mailaka sy teny miafina).
2. Fenoy ny profil mpivarotra (anarana, firenena, fiteny).
3. Mametraha sary mazava sy matihanina.
4. Soraty ny fampahalalana fohy momba anao sy ny talentanao.
5. Ampio ny fahaizanao sy ny fiofanana na traikefa ananao.
6. Mamorona ny "gig" voalohany (ny serivisy hotolotrao).
7. Hamarino ny mailaka sy ny mombamomba anao araka ny takian'ny sehatra.

## Tadidio

Tsy ilaina ny miandry ho tonga lafatra ny zava-drehetra vao manomboka. Manomboka dia hatsaraina rehefa mandroso."""),
        ("APERÇU 2 - UPWORK", 6, """# Topimaso: Upwork

Upwork dia sehatra ahitana asa lehibe sy mirefy ela kokoa noho ny micro-services. Eto ny mpanjifa no mamoaka asa, ary ianao no mandefa tolotra (proposal).

## Ny dingana fototra

1. Mamorona kaonty ary misafidiha ny karazana asa tianao.
2. Mamorona profil feno: lohateny, famaritana, fahaizana, tarif isan'ora.
3. Hamarino ny mombamomba anao.
4. Mitadiava asa mifanaraka aminao ary mandefa "cover letter" mahomby.
5. Ampiasao ny "Connects" amim-pahendrena, satria misy fetra ny isan'ny tolotra azonao alefa.

Hodinihintsika tsikelikely ao amin'ny Module 3 ny dingana tsirairay."""),
        ("REMARQUE", 4, """# Fanamarihana ilaina

Alohan'ny hanohizanao, tsarovy ireto:

- Ny fepetra sy ny fomba fiasan'ny sehatra (ComeUp, Fiverr, Upwork, fandoavam-bola) dia **miova** matetika. Hamarino foana ny lahatsoratra ofisialin'izy ireo.
- Tsy misy **antoka** momba ny fidiram-bola. Miankina amin'ny fahaizanao, ny fotoana ampiasainao ary ny fahamendrehanao ny vokatra.
- Aza mandoa vola amin'ny olona mampanantena asa mora sy tsy misy ezaka. Ny asa marina dia tsy mitaky vola mialoha.
- Ny asa atolotrao dia tsy maintsy tena ataonao mihitsy, ary tsy tokony hanakalo ny asan'ny hafa.""")
    ]),
    ("BASES & FONDATIONS", "Les fondamentaux", [
        ("0.1 Bienvenue & feuille de route", 6, """# Tonga soa eto amin'ny Online Business Academy

Ity fiofanana ity dia manoro anao ny làlana hanombohana ho freelance, mivarotra ny fahaizanao amin'ny Internet.

## Ny lalana horesahintsika

- **Module 1: ComeUp**, sehatra ho an'ny tsena frantsay.
- **Module 2: Fiverr**, tsena iraisam-pirenena.
- **Module 3: Upwork**, asa lehibe sy mirefy ela.
- **Module 4: Prospection directe**, fitadiavana mpanjifa ivelan'ny sehatra.
- **Module 5: Fitantanana mpanjifa**, hitazonana sy hampitomboana ny mpanjifa.
- **Module 6: Fandoavam-bola sy fakana vola**, hahazoana ny vola any Madagasikara.
- **Module 7: Loharano sy fitaovana**, modely vonona hampiasaina.

## Torohevitra

Araho araka ny filaharana ny lesona, ary avy hatrany ampiharo ny zavatra ianarana."""),
        ("0.2 Le Mindset du Freelance rentable", 8, """# Ny toe-tsaina ilaina amin'ny freelance

Tsy fahaizana ara-teknika ihany no mamaritra ny fahombiazana, fa ny fihetsika koa.

## Toe-tsaina manan-danja

- **Faharetana**: mety haharitra herinandro na volana vao tonga ny mpanjifa voalohany.
- **Fahaiza-mianatra**: mianara foana, miova araka ny tsena.
- **Fitandremana**: manaja ny fotoana nomena sy ny fampanantenana nataonao.
- **Fiheverana ny mpanjifa**: mifantoha amin'ny vahaolana omenao azy, fa tsy amin'ny tenanao ihany.

## Fahadisoana mahazatra

- Mivarotra mora loatra ka tsy mahavita mandoa ny fotoana.
- Mandà ny fanitsiana nangatahin'ny mpanjifa.
- Mijanona rehefa mahazo fandavana voalohany.

## Fanazaran-tena

Soraty ny antony manosika anao hanao freelance, ary ny tanjona azonao tratrarina ao anatin'ny 3 volana."""),
        ("0.3 Choisir sa compétence monétisable", 9, """# Misafidy fahaizana azo vidiana

Ny fahaizana azo vidiana dia fahaizana ilain'ny olona ary vonona handoa vola noho izany.

## Dingana

1. **Ataovy lisitra** ny zavatra azonao atao: manoratra, mandika teny, mamolavola sary, mampiasa Excel, manao saisie, mitantana pejy sosialy...
2. **Jereo ny fangatahana**: mitadiava ao amin'ny sehatra hijery raha misy mpanjifa mitady izany.
3. **Jereo ny fifandrafiana**: firy ny olona manolotra ny serivisy mitovy aminao?
4. **Misafidiha iray ihany** hanombohana, ary tsara kokoa raha tena ampy ny fahaizanao.

## Ohatra fahaizana mahazatra

- Fandikan-teny sy fanitsiana lahatsoratra
- Saisie de données sy fandrafetana lahatsoratra
- Sary sy lahatahiry fampiroboroboana (visuels)
- Fanampiana virtoaly (assistant virtuel)

## Fanazaran-tena

Misafidiha fahaizana iray, ary soraty amin'ny fehezanteny iray ny tolotra omenao ho an'ny mpanjifa."""),
        ("0.4 Vendre des micro-services en 2027", 8, """# Mivarotra micro-services

Ny **micro-service** dia serivisy kely, mazava ny votoatiny, ny vidiny ary ny fotoana hanaovana azy.

## Mampiavaka azy

- Vokatra mazava: "Hadika lahatsoratra hatramin'ny 500 teny".
- Vidiny raikitra (na misy dingana: Basic, Standard, Premium).
- Fotoana fanaterana voafaritra.
- Afaka averina amidy imbetsaka.

## Ahoana ny fanaovana azy ho mahomby

1. Mifantoha amin'ny olana tokana ahitana vahaolana.
2. Asehoy mazava ny fandraisan'ny mpanjifa (inona no ho azony).
3. Manomboha amin'ny vidiny mety, ary ovay rehefa manana tombontsoa sy hevitra tsara.
4. Ataovy mazava ny fetra: firy ny fanitsiana azo atao?

## Tadidio

Ny tsena dia miova isan-taona. Araho ny fitaovana vaovao (anisan'izany ny AI) fa aza matahotra azy: mampiasà azy ho fanampiana mba hanatsarana ny kalitaoty."""),
        ("0.4 Les travaux en ligne prometteurs en 2027", 8, """# Asa an-tserasera mampanantena

Ireto misy sehatra asa miha-mivelatra amin'ny Internet. Ny fisafidianana dia miankina amin'ny fahaizanao.

## Sehatra ankapobeny

- **Fanoratana sy fandikan-teny**: lahatsoratra, rakitra, sarin-tsary.
- **Fanampiana virtoaly**: fitantanana mailaka, fandaharam-potoana, saisie.
- **Famolavolana sary**: logo, poster, publication ho an'ny tambajotra sosialy.
- **Fitantanana tambajotra sosialy**: famoahana lahatsoratra, fifandraisana amin'ny mpanaraka.
- **Fanehoan-kevitra na fanoratana kaody (dev web)**, ho an'ireo manana fahaizana ara-teknika.

## Fomba hisafidianana

1. Jereo ny fahaizanao.
2. Jereo ny fangatahana eny an-tsena.
3. Jereo ny fotoana sy fitaovana ananao.

Aza mikatsaka foana ny "asa mahavita vola betsaka haingana": ny fiovam-pahaizana mateza no mitondra vokatra maharitra.""")
    ]),
    ("MODULE 1 : COMEUP (Marché francophone)", "Leçons ComeUp", [
        ("1.1 Comprendre le fonctionnement de ComeUp", 8, """# Fahatakarana ny fiasan'ny ComeUp

ComeUp dia sehatra ahafahan'ny freelance mivarotra serivisy (atao hoe "Comeup" na "service") amin'ny mpanjifa miteny frantsay.

## Fiasa fototra

- Ianao no mamorona ny tolotra (ny "service") miaraka amin'ny vidiny sy ny fotoana.
- Ny mpanjifa no mikaroka, mijery ary mandefa baiko (commande).
- Ny sehatra no mitazona ny vola mandritra ny asa, ary alefa aminao rehefa tapitra ny baiko (araka ny fepetran'ny sehatra).
- Misy komisiona alain'ny sehatra amin'ny vola azonao. Hamarino ny taha ankehitriny ao amin'ny pejy ofisialy.

## Tombony

- Tsena miteny frantsay, mety amin'ny maro any Madagasikara.
- Fanombohana mora ho an'ny micro-services.

## Tadidio

Mamaky ny fepetra fampiasana alohan'ny hanombohana mba ho fantatrao ny fitsipika sy ny fetra."""),
        ("1.2 Création & validation du profil vendeur", 9, """# Famoronana sy fankatoavana ny profil mpivarotra

Ny profil no fandraisana voalohany ny mpanjifa aminao.

## Dingana

1. Mamorona kaonty amin'ny mailaka mahazatra anao.
2. Fenoy ny mombamomba anao: anarana, sary, famaritana fohy.
3. Soraty mazava ny fahaizanao sy ny traikefa (na ny tetikasa nataonao).
4. Ampidiro ny taratasy mety ho takiana hanamarinana ny maha-izy anao.
5. Miandrasa ny fankatoavana avy amin'ny sehatra.

## Torohevitra ho an'ny profil

- Sary mazava, tarehy mivoaka, tsy misy sary hafa.
- Famaritana mifantoka amin'ny **tombony ho an'ny mpanjifa**.
- Soraty tsara ny teny frantsay (tsy misy diso).

## Fahadisoana tokony hialana

- Mampiasa sary na lahatsoratry ny hafa.
- Mampanantena zavatra tsy azo tanterahina."""),
        ("1.4 Créer une vignette de service captivante", 8, """# Mamorona vignette mahaliana

Ny **vignette** (sary kely) no mahatonga ny mpanjifa hanindry ny tolotrao.

## Fitsipika

- Lahatsoratra fohy, lehibe ary mazava mahita.
- Loko mifanindry, tsy mivangongo loatra.
- Sary mazava, tsy misy rano (flou).
- Asehoy ny vokatra azon'ny mpanjifa.

## Fitaovana maimaim-poana azo ampiasaina

- Canva
- Figma (dikan-teny maimaim-poana)

## Fanazaran-tena

Mamorona vignette telo samihafa ho an'ny tolotra iray, ary alao ny hevitry ny namanao hoe iza no mahasarika indrindra.

## Tadidio

Aza mampiasa sary voaaro (copyright): mampiasà sary anao na avy amin'ny banky sary maimaim-poana mampiseho ny alalana."""),
        ("1.5 Décrocher ses 3 premières commandes", 10, """# Mahazo baiko telo voalohany

Ny baiko voalohany no sarotra indrindra, fa azo atao.

## Paikady

1. **Atolory vidiny mety** hanombohana, saingy aza mivarotra mihoatra ny fahaizanao hamita azy.
2. **Ataovy mazava ny famaritana** ny tolotra (inona no ao anatiny, ny fetra, ny fotoana).
3. **Mamoaka tolotra maromaro** mifandray amin'ny fahaizanao hampitombo ny vintana hotadiavina.
4. **Valio haingana** ny hafatra rehetra.
5. **Manainga ny namana sy fianakaviana** hanome fanamarihana marina amin'ny asanao tena izy, raha ilaina ny fisandratana ara-pahalalana.

## Rehefa mahazo baiko

- Hamarino tsara ny fangatahana alohan'ny hanomboka.
- Tano ny fotoana nampanantenaina.
- Ampirisiho ny mpanjifa hamela hevitra rehefa vita ny asa.

## Fanamarihana

Aza mividy fanamarihana sandoka: manimba ny profilanao ary mety hiteraka fanakanana.""")
    ]),
    ("MODULE 2 : FIVERR (L'international)", "Leçons Fiverr", [
        ("2.1 Fonctionnement de l'algorithme Fiverr", 9, """# Ny fiasan'ny algorithme Fiverr

Ny Fiverr dia mampiasa rafitra mandanjalanja ny fampisehoana ny "gigs" amin'ny valin'ny fikarohana.

## Zavatra matetika mitondra vokatra tsara

- **Fifandraisana** amin'ny teny fikarohana (mots-clés) ao amin'ny lohateny sy famaritana.
- **Hafainganam-pandehan'ny valiny** amin'ny mpanjifa.
- **Fanamarihana sy naoty** avy amin'ny mpanjifa.
- **Fotoana fanaterana** voatanana.
- **Isan'ny baiko tapitra** tsara.

## Hevitra

Tsy fantatry ny rehetra tsara ny rafitra manontolo, ary mety miova. Ny tena azo antoka dia ny **mikarakara ny kalitaon'ny serivisy sy ny mpanjifa**.

## Fanazaran-tena

Mitadiava teny fikarohana 5 mifandray amin'ny serivisinao, ary mampitahà amin'ny gigs hafa mitovy."""),
        ("2.2 Configuration du profil vendeur optimisé", 9, """# Fanamboarana profil mpivarotra voavoatra

## Ny singa tokony hotsaraina

- **Sary**: mazava, tarehy mivoaka, fahatsiarovana tsara.
- **Famaritana (bio)**: fohy, mazava, mifantoka amin'ny tombony ho an'ny mpanjifa.
- **Fiteny**: ampio ny fiteny rehetra azonao ampiasaina.
- **Fahaizana**: mifandraika amin'ny serivisinao.
- **Fahazoan-dalana na diplaoma**, raha misy.

## Ohatra fehezanteny famaritana

*"Mpanoratra sy mpandika teny miasa amin'ny teny frantsay sy anglisy. Manampy ny orinasa kely hamorona lahatsoratra mazava sy tsy misy diso."*

## Fahadisoana tokony hialana

- Mampiasa teny maro loatra tsy misy dikany.
- Manao profil tsy feno.
- Manome fampahalalana tsy marina."""),
        ("2.4 Optimiser sa miniature et vidéo de présentation", 9, """# Manatsara ny miniature sy ny horonan-tsary fampiharana

## Miniature

- Mifantoha amin'ny vokatra: inona no ho azon'ny mpanjifa.
- Ampiasao ny habe sy ny endrika takian'ny sehatra.
- Aza mameno lahatsoratra be loatra.

## Horonan-tsary fampahafantarana

- Faharetana fohy (30 hatramin'ny 90 segondra).
- Miresaha mazava, amin'ny feo madio sy tsy misy tabataba.
- Lazao: iza ianao, inona no atolotrao, inona no tombony ho an'ny mpanjifa, ary inona no hataony mba handefasana baiko.
- Ampio subtitle raha afaka.

## Fitaovana

Ampiasao ny findainao, ny jiro voajanahary, ary toerana mangina.

## Fanazaran-tena

Misoràta script 60 segondra, mamoròna horonana, ary angataho amin'olon-kafa ny hevitra alohan'ny handefasana azy.""")
    ]),
    ("MODULE 3 : UPWORK (Les gros contrats)", "Leçons Upwork", [
        ("3.1 Présentation d'Upwork & système de Connects", 9, """# Fanolorana ny Upwork sy ny rafitra "Connects"

Upwork dia sehatra ahafahan'ny orinasa sy ny olona mitady freelance ho an'ny tetikasa lehibe na ho an'ny fiaraha-miasa maharitra.

## Fomba fiasa

1. Ny mpanjifa mamoaka asa.
2. Ny freelance mandefa **proposal** (tolotra).
3. Ny mpanjifa misafidy ary miresaka.
4. Mifanaraka amin'ny fandaharam-potoana: vidiny raikitra na isan'ora.

## Connects

Ny **Connects** dia "vola kely" ampiasaina hanaovana tolotra. Misy fetra ny isan'ny Connects, ka tsy tokony handefa tolotra amin'ny asa rehetra fa **safidio tsara**.

## Soso-kevitra

- Mandefà proposal tsara kokoa fa tsy betsaka.
- Amporisihina ny mamaky tsara ny famaritana alohan'ny handefa.
- Hamarino ny fepetra ankehitriny ao amin'ny pejy ofisialy."""),
        ("3.2 Construire un profil attractif et compétitif", 10, """# Manamboatra profil mahasarika sy mifaninana

## Ny singa lehibe

- **Lohateny**: lazao mazava ny asanao ("Mpandika teny Frantsay-Anglisy | Fanitsiana lahatsoratra").
- **Famaritana**: ny olana voavaha, ny fomba fiasanao, ny vokatra.
- **Portfolio**: asa efa vita, na asa fanazaran-tena mampiseho ny fahaizanao.
- **Tarif isan'ora**: mifanaraka amin'ny fahaizanao sy ny tsena.
- **Fahaizana** sy fitsapana (tests) misy.

## Soso-kevitra

- Soraty ny profil ho an'ny **mpanjifa**: inona no azony avy aminao?
- Ampiasao tarehimarika mazava rehefa azo atao (ohatra: "Nitantana pejy mpanaraka 5 000").
- Aza mamoha zavatra tsy marina.

## Fanazaran-tena

Soraty indray ny famaritanao ao anatin'ny 150 teny, mifantoha amin'ny tombony ho an'ny mpanjifa."""),
        ("3.3 Filtrer les clients sérieux, éviter les arnaques", 10, """# Manavaka ny mpanjifa marina sy miaro tena amin'ny hosoka

## Famantarana tsara

- Mpanjifa manana tantaram-pandoavam-bola voamarina.
- Famaritana asa mazava sy feno.
- Fanamarihana avy amin'ny freelance hafa.

## Famantarana mampitandrina

- Mangataka anao hiresaka any ivelan'ny sehatra tsy misy antony.
- Mangataka vola mialoha, na fividianana fitaovana, na "frais d'inscription".
- Mampanantena vola be amin'ny asa tena mora.
- Tsy mamaly ny fanontaniana mazava.
- Manery anao handray vola ary hamerina ny sasany.

## Fiarovana

- Mitazona ny fifanakalozan-kevitra rehetra ao amin'ny sehatra.
- Aza manao asa tsy voamarina ny fandoavana.
- Mitaraina amin'ny sehatra raha misy olana."""),
        ("3.4 Cover Letter : proposition gagnante", 10, """# Cover Letter: tolotra mahomby

Ny cover letter dia hafatra fohy alefanao miaraka amin'ny proposal.

## Firafitra tsara

1. **Fiantombohana mifandray amin'ny asa**: ampisehoy fa novakinao ny fangatahana.
2. **Ny vahaolana**: lazao fohy ny fomba hanampiananao azy.
3. **Porofo**: ohatra asa nataonao mitovy.
4. **Fanontaniana na dingana manaraka**: ohatra "Ho tianao ve ny hanomezako santionany?"

## Ohatra fohy

*"Salama, novakiko ny fangatahanao momba ny fandikana rakitra 10 pejy. Manana traikefa amin'ny rakitra mitovy aho ary afaka manatanteraka azy ao anatin'ny 3 andro. Ho tianao ve ny hanaovako santionany fohy?"*

## Fahadisoana tokony hialana

- Hafatra mitovy amin'ny rehetra (copier-coller).
- Hafatra lava loatra na mifantoha amin'ny tenanao.
- Fahadisoana tsipelina.""")
    ]),
    ("MODULE 4 : PROSPECTION DIRECTE (Hors plateformes)", "Leçons Prospection", [
        ("4.1 Pourquoi prospecter hors plateformes", 8, """# Nahoana no mitady mpanjifa ivelan'ny sehatra?

## Antony

- Tsy miankina amin'ny sehatra tokana ianao.
- Afaka mifandray mivantana amin'ny mpanjifa ary manamboatra fifandraisana maharitra.
- Mety ho mora kokoa ny fametrahana vidiny marina.

## Fiheverana

- Mila fotoana sy faharetana: tsy misy mpanjifa mivoaka avy hatrany.
- Miaro tena amin'ny fifanarahana mazava (devis, contrat).
- Tandremo ny fepetra fampiasana: misy sehatra mandrara ny fandosirana azy amin'ny mpanjifa tonga tamin'izy ireo. Mamaky ny fitsipika.

## Fanazaran-tena

Soraty ny karazana mpanjifa 3 azonao tadiavina (ohatra: orinasa kely, mpandraharaha, fikambanana)."""),
        ("4.2 Optimiser son profil LinkedIn en parallèle", 9, """# Manatsara ny profil LinkedIn

## Singa lehibe

- **Sary** mazava sy matihanina.
- **Lohateny** milaza ny tolotrao, fa tsy ny asanao ihany.
- **Famintinana (À propos)**: iza no ampiananao, ahoana, inona ny vokatra.
- **Traikefa sy fahaizana**.
- **Fanamarihana** avy amin'ny olon-kafa raha misy.

## Soso-kevitra

- Ampiasao teny fototra mifandray amin'ny serivisinao.
- Mamoròna URL manokana madio.
- Mizara votoatiny ilaina (torohevitra fohy) isan-kerinandro.

## Fanazaran-tena

Soraty indray ny lohatenin'ny profilanao amin'ny endrika: *"Aiza ianao manampy iza hahatratra inona"*."""),
        ("4.3 Trouver ses clients sur LinkedIn", 9, """# Mitady mpanjifa ao amin'ny LinkedIn

## Dingana

1. Faritana ny **mpanjifa mety** (sehatra asa, haben'ny orinasa, firenena).
2. Mampiasà ny fikarohana sy ny sivana mba hahitana olona mifanaraka.
3. Jereo ny profil sy ny lahatsoratra navoakan'izy ireo alohan'ny hifandray.
4. Mandefasa fangatahana fifandraisana miaraka amin'ny hafatra fohy sy manetry tena.

## Zavatra tokony hotandremana

- Aza mandefa hafatra mitovy amin'ny olona maro dia maro mandritra ny fotoana fohy.
- Manaja ny fepetra fampiasana ny LinkedIn.
- Mifantoha amin'ny kalitao fa tsy ny habetsany.

## Tanjona

Mahazo fifampiresahana tena izy, fa tsy fanangonana fifandraisana ihany."""),
        ("4.4 Scripts de prospection à froid (DM & Email)", 10, """# Script prospection à froid (DM sy mailaka)

Ny **prospection à froid** dia ny mifandray amin'ny olona tsy mbola mahalala anao.

## Firafitra hafatra

1. **Anarana sy antony fifandraisana** (inona no nahatonga anao hifandray aminy).
2. **Olana nojerenao** na zavatra hitanao ao amin'ny asany.
3. **Ny hanampianao azy**, fohy.
4. **Fangatahana kely**: "Ho tianao ve ny hodinihana izany?"

## Ohatra

*"Salama Rakoto, hitako fa vao nanokatra pejy vaovao ny orinasanareo. Manampy orinasa kely amin'ny famoronana votoatiny amin'ny teny frantsay aho. Ho tianao ve ny halefako santionany fohy?"*

## Fitsipika

- Fohy (5 hatramin'ny 7 andalana).
- Manaja sy tsy manery.
- Ampifanaraho amin'ny olona tsirairay.
- Manaja ny lalàna momba ny mailaka sy ny fiainana manokana."""),
        ("4.5 Relances stratégiques & closing", 9, """# Fampahatsiarovana (relance) sy famaranana (closing)

## Relance

- Miandrasa 3 ka hatramin'ny 5 andro alohan'ny fampahatsiarovana voalohany.
- Mitondra zavatra vaovao isaky ny relance (santionany, hevitra, fanazavana).
- Tsy mihoatra ny 2 na 3 relance, mba tsy ho tonga fanairana.

## Closing

1. Raisina ny fanontaniana sy ny fisalasalana.
2. Manolotra **fifanarahana mazava**: asa, fotoana, vidiny.
3. Mandefa devis na tolotra an-tsoratra.
4. Manaiky ny fepetra mialoha ny hanombohan'ny asa.

## Fanamarihana

Raha mandà ny mpanjifa, misaora azy ary avelao misokatra ny varavarana ho an'ny ho avy.""")
    ]),
    ("MODULE 5 : GESTION CLIENT & FIDÉLISATION", "Leçons Gestion client", [
        ("5.1 Cadrer le brief et l'onboarding client", 9, """# Manoritra ny brief sy mandray ny mpanjifa vaovao

## Brief mazava

Alohan'ny hanombohana, angataho:

- Ny tanjona sy ny vokatra tiana.
- Ny fotoana farany.
- Ny endrika sy ny fitaovana takiana.
- Ny ohatra sy ny zavatra tsy tiana.
- Ny teti-bola.

## Onboarding

1. Mandefa hafatra fandraisana.
2. Mamintina ny brief an-tsoratra mba hamarinina.
3. Mifanaraka amin'ny dingana, ny fotoana, ary ny isan'ny fanitsiana.
4. Mamaritra ny fomba hifandraisana (mailaka, WhatsApp, ...).

## Tsarovy

Ny brief mazava dia mampihena ny tsy fifankahazoana sy ny fanitsiana tsy tapaka."""),
        ("5.2 Livrer impeccablement & obtenir 5 étoiles", 9, """# Mandefa asa tsy misy tsiny sy mahazo naoty 5 kintana

## Fitsipika

- **Tano ny fotoana** nampanantenainao, na manomàna fotoana fiarovana kely.
- **Hamarino indroa** ny asa alohan'ny handefasana (tsipelina, endrika, rakitra rehetra).
- **Asehoy tsara** ny asa: antsipiriany fohy ny zavatra vita.
- **Manolora fanampiana** kely rehefa alefa (fanazavana, torohevitra).

## Angataho ny fanamarihana

Rehefa afa-po ny mpanjifa, angataho amim-pahalalam-pomba hamela fanamarihana. Aza manery na manome valisoa mifanohitra amin'ny fitsipiky ny sehatra.

## Rehefa misy fanitsiana

Manaiky amim-pahalemem-panahy, ary manatsara haingana amin'ny fetra nifanarahana."""),
        ("5.3 Transformer un client en contrat mensuel", 9, """# Manova mpanjifa ho fifanarahana isam-bolana

Ny mpanjifa mamerina baiko no soatoavina indrindra.

## Fomba

1. Raha vita ny asa voalohany, manolora **fanohizana**: "Misy zavatra hafa hanampiana anao isam-bolana?"
2. Soraty ny **tolotra isam-bolana**: inona no ao anatiny, firy ny isan'ny asa, ny vidiny.
3. Atolory vidiny tsara kokoa noho ny asa tokana mba hahatonga azy ho mahasarika.
4. Soraty ny fifanarahana (contrat na mailaka fanamafisana).

## Tombony

- Fidiram-bola azo ambara mialoha kokoa.
- Fotoana ambany kokoa amin'ny fitadiavana mpanjifa vaovao.

## Tandremo

Aza manaiky asa maro loatra mihoatra ny fahaizanao: tazony ny kalitao."""),
        ("5.4 Gérer les litiges avec professionnalisme", 9, """# Mitantana ny fifandirana am-pahaizana

## Fitsipika ankapobeny

1. **Mitoera** sy aza mamaly mafy fa mamaky tsara ny hafatra.
2. **Mamintina** ny olana araka ny fahazoanao azy.
3. **Mitady vahaolana**: fanitsiana, fanomezana fotoana, na famerenam-bola ampahany araka ny antony.
4. **Soraty** ny zavatra nifanarahana rehetra.

## Raha tsy mety ny fifanarahana

- Ampiasao ny rafitry ny sehatra (fitondrana fitarainana, mediation).
- Tehirizo ny fanamarinana: hafatra, rakitra nafindra, fotoana.
- Aza manitsy na manonona ny mpanjifa an-tsehatra na amin'ny tambajotra sosialy: mety hanimba ny laharanao.

## Fisorohana

Ny fifanarahana an-tsoratra sy ny fifandraisana mazava no fisorohana tsara indrindra.""")
    ]),
    ("MODULE 6 : PAIEMENTS & RETRAITS (Madagascar)", "Leçons Paiements", [
        ("6.1 Encaisser depuis Madagascar : les options", 9, """# Mandray vola avy any Madagasikara: ny safidy

Ny fomba fandraisam-bola dia miankina amin'ny sehatra, ny firenena ary ny fepetra mandeha amin'izao fotoana izao. **Hamarino foana** ao amin'ny pejy ofisialy alohan'ny hanapahanao hevitra.

## Safidy mahazatra

- **Kaonty fandoavam-bola an-tserasera** (ohatra PayPal na Payoneer), araka ny fahazoana azy any amin'ny firenena sy ny sehatra.
- **Famindrana banky** (virement) mivantana.
- **Mobile money** (MVola, Orange Money, Airtel Money) rehefa mampiasa famindrana mifanaraka amin'ny fakana vola.

## Zavatra jerena

- Haben'ny sazy sy ny komisiona.
- Ny fotoana ilaina hahatongavan'ny vola.
- Ny fampiasana fanamarinana ny maha-izy anao (KYC).
- Ny lalàna sy ny fanatitra hetra any Madagasikara."""),
        ("6.2 Créer et configurer son compte PayPal / Payoneer", 10, """# Mamorona sy manamboatra kaonty fandoavam-bola

## Alohan'ny hanombohana

- Mamaritra ny sehatra ilaina araka ny fepetran'ny ComeUp, Fiverr ary Upwork.
- Manomàna taratasy fanamarinana (CIN na pasipaoro) sy adiresy.
- Miomàna mailaka sy laharana finday ampiasaina.

## Dingana ankapobeny

1. Mamorona kaonty amin'ny mailaka maharitra.
2. Fenoy marina ny mombamomba anao, mifanaraka amin'ny taratasy ofisialy.
3. Ampifandraiso ny banky na ny kaontinao raha ilaina.
4. Hamarino ny kaonty amin'ny fanamarinana takiana.
5. Ampio ny fiarovana: **fanamarinana roa dingana** (2FA).

## Tandremo

- Aza zarainao amin'olon-kafa ny kaontinao.
- Aza mamoaka kaody fanamarinana amin'olona.
- Ny mombamomba anao eo amin'ny sehatra dia tsy maintsy mitovy amin'ny an'ny kaonty fandoavam-bola."""),
        ("6.3 Lier Upwork, Fiverr et ComeUp à PayPal / Payoneer", 8, """# Mampifandray ny Upwork, Fiverr ary ComeUp amin'ny kaonty fandoavam-bola

## Fomba ankapobeny

1. Midira amin'ny sehatra tsirairay.
2. Mankanesa amin'ny **Paramètres** → **Fandoavam-bola / Retrait / Paiement**.
3. Misafidiha ny fomba fakana vola tianao ary arahy ny toromarika.
4. Ampifandraiso ny kaontinao ary hamarino ny fifandraisana (mazàna amin'ny mailaka na kaody).
5. Andramo ny fakana vola kely voalohany mba hijerena ny fahombiazan'ny rafitra.

## Fitandremana

- Ny anarana eo amin'ny sehatra sy ny kaonty fandoavam-bola dia tokony hifanaraka.
- Hamarino ny sazy sy ny fotoana fakana vola alohan'ny hanaovana famindrana lehibe.
- Ovay ny fomba raha misy fanovana ao amin'ny sehatra."""),
        ("6.4 Rapatrier son argent : banque & Mobile Money", 9, """# Mamerina ny vola ho any amin'ny banky na mobile money

## Fomba mahazatra

- **Famindrana ho any amin'ny kaonty banky**: tsara ho an'ny vola lehibe, saingy mety misy sazy sy fotoana lavitra.
- **Mobile money** (MVola, Orange Money, Airtel Money): mora ho an'ny vola kely, saingy misy fetra isan'andro/isam-bolana sy sazy.

## Zavatra jerena

1. **Taha fanovana** (ariary / devise).
2. **Sazy** isaky ny dingana.
3. **Fetra** isan'andro sy isam-bolana.
4. **Fotoana**: andro firy ny fakana vola.

## Soso-kevitra

- Aza manao famindrana kely be loatra raha misy sazy raikitra lehibe.
- Tehirizo ny porofo (relevé, reçu) amin'ny famindrana rehetra.
- Mamaky ny lalàna fanamarihana hetra any Madagasikara na manontany manam-pahaizana."""),
        ("6.5 Conseils de gestion financière", 9, """# Torohevitra momba ny fitantanana vola

Ny fidiram-bola amin'ny freelance dia mety tsy tapaka isam-bolana, ka ilaina ny fitandremana.

## Fitsipika tsotra

1. **Mizara ny vola**: ampahany ho an'ny filàna, ampahany ho an'ny fitehirizana, ampahany ho an'ny fandaniana ho an'ny asa (fitaovana, Internet).
2. **Manana vola fiarovana** mba hiatrehana volana tsy misy fidiram-bola.
3. **Mikarakara ny hetra**: fantaro ny adidy ara-pitsarana sy ara-bola any Madagasikara.
4. **Soraty** ny fidiram-bola sy ny fandaniana (taratasy na Excel/Google Sheets).
5. **Aza mandany** avy hatrany ny vola rehetra azonao.

## Fanazaran-tena

Mamoròna takelaka tsotra misy: daty, mpanjifa, vola azo, sazy, vola velabelarina."""),
    ]),
    ("MODULE 7 : RESSOURCES & BOÎTE À OUTILS", "Ressources", [
        ("Templates de Cover Letters", 6, """# Modely Cover Letter

Ampifanaraho amin'ny asa sy ny mpanjifa tsirairay. Aza mamerina mitovy amin'ny rehetra.

## Modely 1: Asa fohy

*Salama [Anarana],*

*Novakiko ny fangatahanao momba ny [asa]. Manana traikefa amin'ny [fahaizana] aho ary nanao [ohatra asa mitovy].*

*Afaka mamita azy ao anatin'ny [fotoana] aho. Ho tianao ve ny hanaovako [santionany]?*

*Misaotra,*
*[Anaranao]*

## Modely 2: Tetikasa lehibe

*Salama [Anarana],*

*Hitako fa mitady [olona/fahaizana] ianao ho an'ny [tetikasa]. Ireto no fomba hanampiako anao:*

- *[Dingana 1]*
- *[Dingana 2]*
- *[Dingana 3]*

*Manana asa efa vita ao amin'ny [lohahevitra mitovy] aho, ary afaka mizara ohatra aminao.*

*Ho tianao ve ny hifampiresaka fohy mba hanamafisana ny filanao?*

*Faly,*
*[Anaranao]*"""),
        ("Modèles de scripts de prospection", 6, """# Modely script prospection

## DM fohy (LinkedIn)

*Salama [Anarana], hitako ny asa ataonao ao amin'ny [orinasa]. Manampy [karazana mpanjifa] amin'ny [vahaolana] aho. Ho tianao ve ny hizara santionany fohy aminao?*

## Mailaka voalohany

**Lohateny:** *Hevitra kely ho an'ny [orinasa]*

*Salama [Anarana],*

*Nahita ny [zavatra hita] ao amin'ny [orinasa] aho, ka nieritreritra fa mety hanampy anao ny [vahaolana]. Nanampy [mpanjifa mitovy] tamin'ny [vokatra] aho.*

*Afaka mandefa santionany fohy aho raha mahaliana anao.*

*Misaotra,*
*[Anaranao]*

## Relance (3 andro taty aoriana)

*Salama [Anarana], manoratra fohy fotsiny aho mba hahafantarana raha nahita ny hafatro teo aloha ianao. Afaka manampy foana aho raha mila.*"""),
        ("Modèles de devis, factures et contrats", 8, """# Modely devis, faktiora ary fifanarahana

## Devis (tolotra vidiny)

- Anaran'ny mpanjifa sy ny anao
- Daty sy laharana
- Famaritana ny asa
- Fotoana fanaterana
- Vidiny (raha misy hetra, ampahafantaro)
- Fepetra fandoavam-bola (ohatra 50 % mialoha, 50 % rehefa vita)
- Fe-potoana manan-kery ny devis

## Faktiora

- Laharana faktiora tokana
- Daty
- Anarana sy adiresy roa tonta
- Lisitry ny asa vita sy ny vidiny
- Totaliny sy ny fomba fandoavana

## Fifanarahana tsotra

1. Fari-piadiana (asa, vokatra)
2. Fotoana
3. Vidiny sy fandoavana
4. Fanitsiana azo atao
5. Fiarovana ny fifampiresahana (confidentialité)
6. Fanapahana ny fifanarahana

**Fanamarihana:** ny modely ireto dia ohatra ankapobeny fa tsy torohevitra ara-dalàna. Raha tetikasa lehibe dia mitadiava manam-pahaizana."""),
        ("Boîte à outils gratuits", 6, """# Fitaovana maimaim-poana

## Famolavolana

- **Canva**: sary, poster, vignette.
- **Figma**: famolavolana rindrambaiko.

## Fanoratana sy fandikana

- **LanguageTool**: fanamarinana tsipelina.
- **Google Docs**: fiaraha-miasa amin'ny mpanjifa.

## Fandaharam-potoana sy fitantanana

- **Trello** na **Notion**: fitantanana asa.
- **Google Calendar**: fandaharam-potoana.

## Fifandraisana

- **Zoom** na **Google Meet**: fivoriana an-tserasera.
- **WhatsApp**, **Gmail**: fifandraisana haingana.

## Fitantanana vola

- **Google Sheets**: fandaharana fidiram-bola.

**Fanamarihana:** ny fepetra maimaim-poana dia mety miova. Hamarino ao amin'ny tranonkala ofisialin'ny tsirairay."""),
    ]),
]


class Command(BaseCommand):
    help = "Crée la formation « Online Business Academy » (contenu en malagasy). Idempotent."

    @transaction.atomic
    def handle(self, *args, **options):
        if Course.objects.filter(slug=SLUG).exists():
            self.stdout.write("Online Business Academy existe déjà : rien à faire.")
            return
        instructor = (
            User.objects.filter(role=Role.SUPER_ADMIN).order_by("id").first()
            or User.objects.filter(role=Role.ADMIN).order_by("id").first()
        )
        category = Category.objects.filter(
            school__name="École de Freelance", name="Création de profil professionnel"
        ).first()
        if instructor is None or category is None:
            self.stdout.write(self.style.WARNING("Administrateur ou catégorie introuvable : formation non créée."))
            return

        total = sum(minutes for _, _, lessons in MODULES for _, minutes, _ in lessons)
        course = Course.objects.create(
            category=category, instructor=instructor, slug=SLUG,
            title="Online Business Academy : réussir en freelance (ComeUp, Fiverr, Upwork)",
            summary="Fiofanana feno hanombohana ho freelance: ComeUp, Fiverr, Upwork, fitadiavana mpanjifa, fitantanana mpanjifa ary fandoavam-bola any Madagasikara.",
            description=(
                "Online Business Academy dia fiofanana mandalo amin'ny dingana rehetra ilaina hanombohana sy hampandroso asa freelance: "
                "ny fototra sy ny toe-tsaina, ny sehatra ComeUp, Fiverr ary Upwork, ny fitadiavana mpanjifa mivantana, "
                "ny fitantanana ny mpanjifa, ary ny fandraisam-bola sy fakana vola any Madagasikara. "
                "Voalohany amin'ny teny malagasy ny fanazavana, miaraka amin'ny teny teknika frantsay."
            ),
            objectives=(
                "- Misafidy fahaizana azo vidiana\n- Mamorona profil sy serivisy mahomby ao amin'ny ComeUp, Fiverr ary Upwork\n"
                "- Mitady mpanjifa ivelan'ny sehatra\n- Mitantana ny mpanjifa sy mamerina azy\n- Mahazo ny vola any Madagasikara"
            ),
            prerequisites="Fahaizana iray azo atolotra, finday na solosaina misy Internet.",
            skills="Freelance, profil mpivarotra, cover letter, prospection, fitantanana mpanjifa, fandoavam-bola",
            success_criteria="Manana profil feno ao amin'ny sehatra iray farafaharatsiny, tolotra iray navoaka ary lisitry ny mpanjifa mety.",
            level=Level.DEBUTANT, duration_minutes=total, language="mg", is_premium=False, price=0,
            status=CourseStatus.PUBLISHED, published_at=timezone.now(),
        )
        lessons_count = 0
        for m_order, (m_title, c_title, lessons) in enumerate(MODULES, start=1):
            module = Module.objects.create(course=course, title=m_title, order=m_order, is_free_preview=(m_order <= 2))
            chapter = Chapter.objects.create(module=module, title=c_title, order=1)
            for l_order, (title, minutes, content) in enumerate(lessons, start=1):
                Lesson.objects.create(
                    chapter=chapter, title=title, lesson_type=LessonType.TEXT, content=content.strip(),
                    duration_minutes=minutes, order=l_order, is_free=True,
                )
                lessons_count += 1
        self.stdout.write(self.style.SUCCESS(f"Online Business Academy créée : {len(MODULES)} modules, {lessons_count} leçons."))
