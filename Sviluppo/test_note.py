import copy,json,runpy,unittest
from pathlib import Path

clean=runpy.run_path(str(Path(__file__).resolve().parents[1]/"pulizia.py"))["sanitize_notes"]
PUBLIC='**sky** # light  {"type":"example", "value": 2}'

def sample():
    def node(i,kind):
        return dict(id=i,type=kind,pos=[i*310,30],size=[260,140],flags={},order=i-1,mode=0,
                    inputs=[],outputs=[],properties={},widgets_values=[])
    note=node(1,"MarkdownNote")
    note["widgets_values"]=["PRIVATE_Alpha"]
    src=node(2,"EmptyLatentImage")
    src["outputs"]=[dict(name="LATENT",type="LATENT",links=[8,9])]
    src["widgets_values"]=[512,512,1]
    dst=node(3,"VAEDecode")
    dst["inputs"]=[dict(name="samples",type="LATENT",link=9),dict(name="vae",type="VAE",link=10)]
    dst["outputs"]=[dict(name="IMAGE",type="IMAGE",links=None)]
    extra=dict(standalone=json.dumps(note),double=json.dumps(json.dumps(note)),
               wrapped="prefix "+json.dumps({"nodes":[note]})+" suffix",
               ordinary=PUBLIC,linkExtensions=[{"id":8,"parentId":1}],
               reroutes=[dict(id=1,pos=[50,100],linkIds=[8,10])])
    return dict(last_node_id=3,last_link_id=10,nodes=[note,src,dst],
                links=[[8,2,0,1,0,"LATENT"],[9,2,0,3,0,"LATENT"],[10,1,0,3,1,"VAE"]],
                groups=[],config={},extra=extra,version=0.4)

class Notes(unittest.TestCase):
    def test_graph(self):
        graph=sample()
        before=copy.deepcopy(graph)
        out=clean(graph)
        self.assertEqual(graph,before)
        self.assertEqual(clean(out),out)
        self.assertNotIn("PRIVATE",json.dumps(out))
        self.assertEqual(out["extra"]["ordinary"],PUBLIC)
        self.assertEqual(out["links"],graph["links"][1:2])
        self.assertEqual(out["nodes"][0]["outputs"][0]["links"],[9])
        self.assertEqual([x["link"] for x in out["nodes"][1]["inputs"]],[9,None])
        self.assertEqual(out["extra"]["linkExtensions"],[])
        self.assertEqual(out["extra"]["reroutes"][0]["linkIds"],[])

    def test_subgraph(self):
        sub=sample()
        sub["links"]=[dict(id=i,origin_id=a,origin_slot=x,target_id=b,target_slot=y,type=t)
                      for i,a,x,b,y,t in sub["links"]]
        sub["floatingLinks"]=[dict(id=11,origin_id=1,target_id=3)]
        sub["inputs"]=[dict(linkIds=[8,9,10,11])]
        out=clean({"definitions":{"subgraphs":[sub]}})["definitions"]["subgraphs"][0]
        self.assertEqual(out["inputs"][0]["linkIds"],[9])
        self.assertEqual(out["floatingLinks"],[])
        self.assertEqual(out["links"],sub["links"][1:2])
        self.assertNotIn("PRIVATE",json.dumps(out))

    def test_api(self):
        api={"1":{"class_type":"Markdown Note","inputs":{"text":"PRIVATE"}},
             "2":{"class_type":"CLIPTextEncode","inputs":{"text":PUBLIC,"clip":["3",0],"note":["1",0]}},
             "3":{"class_type":"LoadCLIP","inputs":{}}}
        out=clean({"nested":json.dumps(api)})
        self.assertNotIn("PRIVATE",json.dumps(out))
        self.assertEqual(json.loads(out["nested"])["2"]["inputs"],dict(text=PUBLIC,clip=["3",0]))
