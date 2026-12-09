import { Link } from "react-router-dom";

import { Alert, Container } from "../components/ui";
import { useDocumentTitle } from "../lib/hooks";

export default function Community() {
  useDocumentTitle("Communauté");
  return (
    <Container className="max-w-2xl py-12 text-center">
      <p className="text-5xl" aria-hidden>💬</p>
      <h1 className="mt-4 text-2xl font-bold">La communauté arrive bientôt</h1>
      <div className="mt-4 text-left">
        <Alert kind="info">L'espace d'échange (groupes par école, publications, commentaires) est prêt côté serveur ; son interface sera ajoutée dans la prochaine mise à jour.</Alert>
      </div>
      <Link to="/formations" className="btn-primary mt-6">Parcourir les formations</Link>
    </Container>
  );
}
