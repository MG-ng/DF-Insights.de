"""predictionPlots.py draws the /prediction heatmaps from the database views.

The images are not in git; the server draws them from its own database. These
tests check that the script covers every image the page links, and draw real
images from a small stand-in for the Dunkelflauten views.
"""
import re

import pytest

from config import WORK_DIR
from Helper import VIEW_NAME_DUNKELFLAUTEN_STATS


TEMPLATE = WORK_DIR / "templates" / "prediction.html"


def template_thresholds():
	match = re.search( r"\[([\d,\s]+)\]\.map\(option", TEMPLATE.read_text( encoding = "utf-8" ) )
	assert match, "threshold list not found in prediction.html"
	return [ int( value ) for value in match.group( 1 ).split( "," ) ]


def test_thresholds_match_the_page():
	import predictionPlots
	assert tuple( template_thresholds() ) == predictionPlots.THRESHOLDS


def test_page_links_the_files_the_script_writes( client ):
	import predictionPlots
	page = client.get( "/prediction" ).get_data( as_text = True )
	for method in predictionPlots.METHODS:
		name = predictionPlots.plot_path( 35, method ).relative_to( WORK_DIR / "static" ).as_posix()
		assert f"/static/{name}" in page


@pytest.mark.usefixtures( "database" )
def test_draws_every_heatmap_from_the_views( tmp_path ):
	import psycopg2
	from sqlalchemy import create_engine

	import predictionPlots
	from config import DB_PARAMS, sqlalchemy_database_url

	thresholds = ( 25, 35 )
	views = [ VIEW_NAME_DUNKELFLAUTEN_STATS + str( t ) for t in thresholds ]
	connection = psycopg2.connect( **DB_PARAMS )
	try:
		with connection, connection.cursor() as cursor:
			for view in views:
				# Same kinds of columns as the real view: BIGINT, NUMERIC (Decimal) and BOOLEAN
				cursor.execute( f"""
					DROP TABLE IF EXISTS {view};
					CREATE TABLE {view} AS
					SELECT 1600000000000::BIGINT + n * 864000000::BIGINT AS start_time,
					       (n * 1.5 + 2)::DECIMAL(8, 2)       AS duration_days,
					       (100 - n * 3.25)::DECIMAL(8, 2)    AS wind_speed_100_avg,
					       n % 2 = 0                          AS dp_in_before_after_range,
					       7                                  AS constant_column
					FROM generate_series(1, 12) AS n;
				""" )  # nosec B608 # test-only table names from a constant
		engine = create_engine( sqlalchemy_database_url() )
		written = predictionPlots.generate( engine, thresholds, predictionPlots.METHODS, tmp_path )
	finally:
		with connection, connection.cursor() as cursor:
			for view in views:
				cursor.execute( f"DROP TABLE IF EXISTS {view};" )  # nosec B608
		connection.close()

	expected = { predictionPlots.plot_path( t, m, tmp_path ) for t in thresholds for m in predictionPlots.METHODS }
	assert set( written ) == expected
	for path in expected:
		assert path.read_bytes()[ :3 ] == b"\xff\xd8\xff", f"{path.name} is not a JPEG"
	assert not list( tmp_path.glob( ".*.partial" ) ), "temporary files left behind"
