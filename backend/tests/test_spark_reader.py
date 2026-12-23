from datetime import date

from tensift.ingestion.spark_reader import raw_schema, read_raw_dataframe


def test_releves_bruts_dans_spark(spark, real_files):
    frame, reports = read_raw_dataframe(spark, real_files)
    assert frame.schema == raw_schema()
    assert frame.count() == 610
    per_file = {row["fichier"]: row["count"] for row in frame.groupBy("fichier").count().collect()}
    assert per_file == {r.fichier: r.releves for r in reports}
    flagged = frame.filter("size(anomalies) > 0").select("date").distinct().collect()
    assert [row["date"] for row in flagged] == [date(2026, 11, 8)]
    # une ligne par (date, barrage) : aucun doublon à la lecture
    assert frame.select("date", "barrage_id").distinct().count() == 610
