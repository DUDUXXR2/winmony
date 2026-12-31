import json,unittest
from pin_host_overlay import remove_confirmed_bare_pin

class PinHostOverlayTests(unittest.TestCase):
    def setUp(self):
        self.bare={"name":"pin_auth_host","path":["/vendor/bin/hdf_devhost"],"writepid":["/dev/cpuset/foreground/cgroup.procs"]}
        self.unrelated={"name":"unrelated","path":["/vendor/bin/hdf_devhost"],"permission":["keep"]}
        self.schedule={"jobs":[{"name":"keep"}],"services":[self.bare,self.unrelated]}
        self.hosts={"services":[{"name":n,"path":["/vendor/bin/hdf_devhost","-i",str(i),"-n",n],"uid":n,"gid":[n]} for i,n in ((26,"pin_auth_host"),(27,"user_auth_host"))]}
    def run_plan(self):
        return json.loads(remove_confirmed_bare_pin(json.dumps(self.schedule),json.dumps(self.hosts)))
    def test_only_duplicate_removed(self):
        self.assertEqual(self.run_plan(),{"jobs":self.schedule["jobs"],"services":[self.unrelated]})
    def test_no_full_original_host_no_change(self):
        self.hosts["services"].pop()
        with self.assertRaises(ValueError):self.run_plan()
    def test_no_permission_removal(self):
        self.bare["permission"]=["keep"]
        with self.assertRaises(ValueError):self.run_plan()
    def test_no_ambiguous_duplicate(self):
        self.schedule["services"].append(dict(self.bare))
        with self.assertRaises(ValueError):self.run_plan()
