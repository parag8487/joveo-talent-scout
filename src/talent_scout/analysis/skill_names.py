"""Skills that go by several names: the name we report, then the other spellings.

Case, spaces and punctuation are ignored when comparing, so "power-bi" needs no entry. A
skill that is missing here is still counted; only its variants are not merged.
"""

SKILL_NAMES: dict[str, list[str]] = {
    # Data
    "SQL": [],
    "PostgreSQL": ["Postgres", "Postgre SQL"],
    "MySQL": [],
    "SQL Server": ["MSSQL", "MS SQL", "Microsoft SQL Server", "T-SQL"],
    "Python": ["Python 3"],
    "R": ["R programming", "R language"],
    "Excel": ["MS Excel", "Microsoft Excel", "Advanced Excel"],
    "Power BI": ["Microsoft Power BI", "MS Power BI"],
    "Tableau": [],
    "Looker": ["Looker Studio", "Google Data Studio"],
    "pandas": [],
    "Statistics": ["Statistical analysis"],
    "A/B testing": ["AB tests"],
    "ETL": ["ELT", "ETL pipelines"],
    "Data visualization": ["Data visualisation", "Dataviz"],
    "Google Analytics": ["GA4"],
    "dbt": ["Data build tool"],
    "Snowflake": [],
    "BigQuery": ["Google BigQuery"],
    "Apache Spark": ["Spark", "PySpark"],
    "Airflow": ["Apache Airflow"],
    "Machine learning": ["ML"],
    # Software
    "Java": [],
    "JavaScript": ["JS"],
    "TypeScript": ["TS"],
    "React": ["ReactJS", "React.js"],
    "Angular": ["AngularJS"],
    "Vue.js": ["Vue"],
    "Node.js": ["Node"],
    "Go": ["Golang"],
    "C#": ["C Sharp"],
    "C++": ["CPP", "C/C++"],
    ".NET": ["dotnet", "ASP.NET", ".NET Core"],
    "AWS": ["Amazon Web Services"],
    "Azure": ["Microsoft Azure"],
    "Google Cloud": ["GCP", "Google Cloud Platform"],
    "Docker": [],
    "Kubernetes": ["k8s"],
    "Terraform": [],
    "CI/CD": ["Continuous integration"],
    "Git": [],
    "REST APIs": ["REST", "RESTful", "RESTful APIs"],
    "GraphQL": [],
    "Microservices": ["Microservices architecture"],
    "Linux": [],
    "MongoDB": ["Mongo"],
    "Kafka": ["Apache Kafka"],
    "Spring Boot": ["Spring"],
    "Django": [],
    # Engineering
    "AutoCAD": [],
    "Civil 3D": ["AutoCAD Civil 3D"],
    "Revit": [],
    "STAAD Pro": ["STAAD"],
    "SolidWorks": [],
    "MATLAB": [],
    "Structural analysis": ["Structural design"],
    "Project management": [],
    "PE license": ["Professional Engineer license", "PE licence"],
    "OSHA": ["OSHA 10", "OSHA 30"],
    "MS Project": ["Microsoft Project"],
    # Healthcare
    "RN license": ["RN", "Registered Nurse license", "RN licence"],
    "BLS": ["Basic Life Support"],
    "ACLS": ["Advanced Cardiac Life Support"],
    "EMR": ["EHR", "Electronic medical records", "Electronic health records"],
    "Patient care": [],
    # Business
    "Salesforce": ["SFDC"],
    "CRM": [],
    "SAP": [],
    "Stakeholder management": ["Stakeholder engagement"],
    "Microsoft Office": ["MS Office", "Office 365", "Microsoft 365"],
}

# Names that are also everyday words. In running text they count only when written with
# these capitals, and the ones that are too short or too common do not count at all.
CAPITALS_MATTER = {"Excel", "React", "REST", "Spark", "Spring", "Node", "Angular", "Looker"}
NOT_IN_RUNNING_TEXT = {"R", "Go", "TS", "JS", "ML", "RN", "Vue", "Statistics"}
