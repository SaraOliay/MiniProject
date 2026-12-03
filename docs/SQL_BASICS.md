
# SQL Basics - Traffic Violations Database

**Author:** Fatemeh Alborzi  
**US:** US-11 / PR-20  
**Date:** December 2, 2026

## Database: PostgreSQL
Host: localhost, Port: 5432, Database: traffic_violations_db

## Table: violations
- violation_id (PRIMARY KEY)
- violation_date (TIMESTAMP)
- fine_amount (INTEGER)
- violation_type (VARCHAR)
- city (VARCHAR)
- district (VARCHAR - optional)
- vehicle_type (VARCHAR - optional)
- is_repeat_offender (BOOLEAN - optional)
- latitude, longitude (NUMERIC - optional)

## Basic Queries

SELECT COUNT(*) FROM violations;
SELECT SUM(fine_amount) FROM violations;
SELECT city, COUNT(*) FROM violations GROUP BY city;
SELECT violation_type, AVG(fine_amount) FROM violations GROUP BY violation_type;

## Python Connection
import psycopg2
connection = psycopg2.connect(host="localhost", database="traffic_violations_db", user="postgres")

Eof
