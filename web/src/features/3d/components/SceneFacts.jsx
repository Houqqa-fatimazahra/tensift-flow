import "./SceneFacts.css";

/**
 * Valeurs utilisées par la scène, en tableau : ce que montre l'image, lisible sans elle
 * (lecteurs d'écran, impression, vérification par le jury).
 *
 * @param {{ caption: string, columns: string[], rows: string[][] }} props
 */
export default function SceneFacts({ caption, columns, rows }) {
  return (
    <div className="scene-facts">
      <table className="scene-facts__table">
        <caption className="scene-facts__caption">{caption}</caption>
        <thead>
          <tr>
            {columns.map((column) => (
              <th key={column} scope="col">
                {column}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row[0]}>
              {row.map((cell, i) =>
                i === 0 ? (
                  <th key={i} scope="row">
                    {cell}
                  </th>
                ) : (
                  <td key={i}>{cell}</td>
                ),
              )}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
