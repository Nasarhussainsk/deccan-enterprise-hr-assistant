from hr_assistant.rag.ingestion import parse_handbook

def test_handbook_ingestion_finds_all_metadata_policies():
    docs=parse_handbook('data/source/handbook.pdf')
    policies={d['metadata']['policy_id'] for d in docs}
    assert len(policies-{ 'unmatched' })==203

def test_handbook_policy_tier_matches_database_metadata():
    docs=parse_handbook('data/source/handbook.pdf')
    by_policy={d['metadata']['policy_id']:d['metadata']['access_tier'] for d in docs if d['metadata']['policy_id']!='unmatched'}
    assert by_policy['DFS-MGR-27.3']=='MGR'
    assert by_policy['DFS-HRF-28.2']=='HR'
    assert by_policy['DFS-LV-7.2']=='ALL'

def test_handbook_preserves_pdf_and_printed_page_separately():
    docs=parse_handbook('data/source/handbook.pdf')
    item=next(d for d in docs if d['metadata']['policy_id']=='DFS-LV-7.2')
    assert item['metadata']['page_number']>=1
    assert item['metadata']['pdf_page_index']==item['metadata']['page_number']-1
    assert item['metadata']['printed_page_number'] is not None
