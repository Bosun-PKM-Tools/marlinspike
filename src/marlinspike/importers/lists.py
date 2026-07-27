import csv
import io
from typing import List, Dict, Any

def parse_goodreads_csv(csv_content: str) -> List[Dict[str, Any]]:
    """
    Parses Goodreads CSV book export.
    Maps: Title, Author, ISBN, My Rating, Average Rating, Publisher, Number of Pages, Year Published, Date Read, Bookshelves.
    """
    books = []
    f = io.StringIO(csv_content.strip())
    reader = csv.DictReader(f)
    
    for row in reader:
        title = row.get("Title")
        if not title:
            continue
            
        books.append({
            "title": title,
            "author": row.get("Author"),
            "isbn": row.get("ISBN"),
            "my_rating": row.get("My Rating"),
            "average_rating": row.get("Average Rating"),
            "pages": row.get("Number of Pages"),
            "bookshelves": [b.strip() for b in row.get("Bookshelves", "").split(",") if b.strip()],
            "date_read": row.get("Date Read") or row.get("Date Added"),
            "review": row.get("My Review") or "",
            "source": "goodreads"
        })
    return books

def parse_imdb_watchlist_csv(csv_content: str) -> List[Dict[str, Any]]:
    """
    Parses IMDb watchlist CSV export.
    Maps: Position, Const (ID), Created, Modified, Description, Title, URL, Title Type, IMDb Rating, Runtime (mins), Year, Genres, Num Votes, Release Date, Directors.
    """
    media = []
    f = io.StringIO(csv_content.strip())
    reader = csv.DictReader(f)
    
    for row in reader:
        title = row.get("Title")
        if not title:
            continue
            
        media.append({
            "title": title,
            "imdb_id": row.get("Const"),
            "type": row.get("Title Type"), # e.g. movie, tvSeries
            "imdb_rating": row.get("IMDb Rating"),
            "runtime_mins": row.get("Runtime (mins)"),
            "year": row.get("Year"),
            "genres": [g.strip() for g in row.get("Genres", "").split(",") if g.strip()],
            "directors": row.get("Directors") or "",
            "url": row.get("URL"),
            "source": "imdb"
        })
    return media
