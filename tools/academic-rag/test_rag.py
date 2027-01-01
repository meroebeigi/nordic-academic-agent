"""Offline tests: fictional records only, no network, no candidate documents."""
import importlib.util
import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from rag import HashingEncoder, Index, evidence_pack, extract, chunks, write_pack

ACADEMIC={"id":"vacancy-1","label":"Fictional vacancy","kind":"vacancy",
          "url":"https://example.org/vacancy","checked_on":"2025-01-01"}
CANDIDATE={"id":"cv-1","label":"Fictional CV","kind":"cv"}


class RagTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.encoder=HashingEncoder()
        self.a=self.open_index("academic", "shared")
        self.c=self.open_index("candidate", "candidate-A")
    def open_index(self,corpus,owner):
        idx=Index(self.root/(owner+".sqlite3"),corpus,owner,self.encoder,create=True)
        self.addCleanup(idx.db.close)
        return idx
    def add(self,index,meta,text):
        path=self.root/(meta["id"]+".txt")
        path.write_text(text,encoding="utf-8")
        return index.ingest(path,meta)
    def populate(self):
        self.add(self.a,ACADEMIC,"Alkaline electrolyzer research requires CFD fluid dynamics and computational modelling.")
        self.add(self.a,ACADEMIC|{"id":"vacancy-2","label":"Other vacancy"},"Literary history medieval manuscripts and manuscript archives.")
        self.add(self.a,ACADEMIC|{"id":"vacancy-3","label":"Other research"},"Genomic sequencing plant biodiversity and conservation.")
        self.add(self.c,CANDIDATE,"Fictional candidate developed CFD modelling for alkaline electrolyzer manifolds. PRIVATE-MARKER")
    def test_retrieval_rank_and_citations(self):
        self.populate()
        results=self.a.retrieve("CFD electrolyzer",k=3)
        self.assertEqual(results[0]["document_id"],"vacancy-1")
        self.assertIn("requires CFD",results[0]["text"])
        self.assertTrue(results[0]["citation"].startswith("academic:vacancy-1:"))
        self.assertEqual(results[0]["source_url"],ACADEMIC["url"])
        self.assertIn("lines 1-1",results[0]["locator"])
        self.assertEqual(self.a.retrieve("CFD electrolyzer",document_ids=["vacancy-2"]),[])
    def test_small_retrieval_evaluation(self):
        self.populate()
        # Synthetic offline relevance judgments; not evidence of real-world performance.
        queries=[("CFD computational modelling","vacancy-1"),
                 ("medieval manuscripts","vacancy-2"),
                 ("plant biodiversity","vacancy-3")]
        reciprocal_ranks=[]
        for query,wanted in queries:
            ids=[r["document_id"] for r in self.a.retrieve(query,k=3)]
            self.assertIn(wanted,ids)
            reciprocal_ranks.append(1/(ids.index(wanted)+1))
        self.assertEqual(sum(reciprocal_ranks)/len(queries),1)
    def test_candidate_separation_and_scope(self):
        self.populate()
        public=evidence_pack(self.a,"CFD electrolyzer")
        self.assertNotIn("PRIVATE-MARKER",json.dumps(public))
        self.assertEqual(public["candidate_evidence"],[])
        with self.assertRaises(ValueError):
            evidence_pack(self.a,"CFD",candidate=self.c)
        with self.assertRaises(ValueError):
            evidence_pack(self.a,"CFD",mode="candidate_assessment")
        with self.assertRaises(ValueError):
            Index(self.c.path,"academic","shared",self.encoder)
        with self.assertRaises(ValueError):
            Index(self.c.path,"candidate","candidate-B",self.encoder)
        pack=evidence_pack(self.a,"CFD electrolyzer",candidate=self.c,mode="candidate_assessment")
        self.assertIn("PRIVATE-MARKER",pack["candidate_evidence"][0]["text"])
        self.assertIsNone(pack["candidate_evidence"][0]["source_url"])
        self.assertEqual(pack["review_status"],"unreviewed")
        self.assertEqual(pack["candidate_index_revision"],self.c.revision())
    def test_index_revision_and_atomic_replace(self):
        self.populate()
        old=self.a.retrieve("CFD")[0]
        before=self.a.revision()
        self.add(self.a,ACADEMIC,"Battery thermal management CFD heat transfer.")
        updated=self.a.retrieve("CFD")[0]
        self.assertNotEqual(old["citation"],updated["citation"])
        self.assertNotEqual(before,self.a.revision())
        self.assertEqual(self.a.delete("vacancy-1"),1)
        self.assertEqual(self.a.retrieve("CFD",document_ids=["vacancy-1"]),[])
    def test_unknown_and_scanned(self):
        self.populate()
        self.assertEqual(self.a.retrieve("zzzzqqqxxxx"),[])
        path=self.root/"empty.txt"; path.write_text("   ",encoding="utf-8")
        with self.assertRaises(ValueError):
            self.c.ingest(path,CANDIDATE)
    def test_docx_and_locators(self):
        path=self.root/"example.docx"
        with zipfile.ZipFile(path,"w") as archive:
            archive.writestr("word/document.xml",'<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>Fictional research</w:t></w:r></w:p></w:body></w:document>')
        _,sections,missing=extract(path)
        self.assertEqual(sections,[("paragraph 1","Fictional research")])
        self.assertEqual(missing,[])
        locator,excerpt=list(chunks(sections))[0]
        self.assertIn("paragraph 1",locator)
        self.assertEqual(excerpt,"Fictional research")
    @unittest.skipUnless(importlib.util.find_spec("pypdf"),"requires pypdf")
    def test_blank_pdf_rejected(self):
        from pypdf import PdfWriter
        f=self.root/"scanned.pdf"
        writer=PdfWriter();writer.add_blank_page(width=100,height=100)
        writer.write(f)
        with self.assertRaisesRegex(ValueError,"no text extracted"):
            extract(f)
    @unittest.skipUnless(importlib.util.find_spec("pypdf"),"requires pypdf")
    def test_pdf_text_page_locator(self):
        from pypdf import PdfWriter
        from pypdf.generic import DictionaryObject, NameObject, DecodedStreamObject
        writer=PdfWriter()
        page=writer.add_blank_page(width=400,height=200)
        font=DictionaryObject({NameObject("/Type"):NameObject("/Font"),NameObject("/Subtype"):NameObject("/Type1"),NameObject("/BaseFont"):NameObject("/Helvetica")})
        page[NameObject("/Resources")]=DictionaryObject({NameObject("/Font"):DictionaryObject({NameObject("/F1"):writer._add_object(font)})})
        stream=DecodedStreamObject();stream.set_data(b"BT /F1 14 Tf 10 100 Td (Fictional CFD research) Tj ET")
        page[NameObject("/Contents")]=writer._add_object(stream)
        path=self.root/"text.pdf";writer.write(path)
        _,sections,missing=extract(path)
        self.assertIn("Fictional CFD research",sections[0][1])
        self.assertEqual(sections[0][0],"page 1")
        self.assertEqual(missing,[])

    def test_output_no_overwrite_and_unsafe_source(self):
        self.populate()
        pack=evidence_pack(self.a,"CFD")
        path=self.root/"pack.json"
        write_pack(path,pack)
        self.assertEqual(json.loads(path.read_text(encoding="utf-8")),pack)
        with self.assertRaises(FileExistsError):
            write_pack(path,pack)
        with self.assertRaises(ValueError):
            self.add(self.a,ACADEMIC|{"url":"https://user:pass@example.org"},"text")
        from rag import REPO
        with self.assertRaises(ValueError):
            write_pack(REPO/"sensitive-test.json",pack)
    def test_embedding_backend_mismatch(self):
        self.populate()
        class Other(HashingEncoder):
            name="incompatible"
        with self.assertRaises(ValueError):
            Index(self.a.path,"academic","shared",Other())


if __name__=="__main__":
    unittest.main()
