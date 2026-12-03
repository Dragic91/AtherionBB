using System;
using System.Collections.Generic;
using System.IO;
using System.Text;
using CASCLib;
using MultiConverter.Lib;
using MultiConverter.Lib.Converters;

class Program
{
    static CASCHandler cas;
    static Dictionary<uint, string> names = new Dictionary<uint, string>();
    static string outDir;

    static int Main(string[] args)
    {
        if (args.Length < 4) { Console.WriteLine("usage: AthM2 <wowPath> <fdid> <outDir> <listfile> [convert]"); return 2; }
        string wow = args[0]; uint fdid = uint.Parse(args[1]); outDir = Path.GetFullPath(args[2]); string list = args[3];
        bool convert = args.Length > 4 && args[4] == "convert";
        Directory.CreateDirectory(outDir);
        foreach (var line in File.ReadLines(list))
        {
            int i = line.IndexOf(';');
            if (i > 0 && uint.TryParse(line.AsSpan(0, i), out var id)) names[id] = line.Substring(i + 1);
        }
        Listfile.Initialize(list);
        cas = CASCHandler.OpenLocalStorage(wow, "wow");
        cas.Root.SetFlags(LocaleFlags.enUS, false, false, false);
        Console.WriteLine($"storage open, build {cas.Config.BuildName}");

        string m2 = Extract(fdid, "m2");
        if (m2 == null) { Console.WriteLine("model not found"); return 1; }
        var refs = ReadChunks(m2);
        foreach (var (kind, id) in refs) Extract(id, kind);
        Console.WriteLine($"extracted {refs.Count + 1} files into {outDir}");
        if (convert)
        {
            Directory.SetCurrentDirectory(outDir);
            var conv = new M2Converter(m2, false);
            if (conv.Fix()) { conv.Save(); Console.WriteLine("converted: " + m2); }
            else Console.WriteLine("converter: no fix needed or failed");
        }
        return 0;
    }

    static string Extract(uint id, string kind)
    {
        string rel = names.TryGetValue(id, out var n) ? n : (kind == "blp" ? $"Unk/blp/m2/{id}.blp" : $"unk/{id}.{kind}");
        string path = Path.Combine(outDir, rel.Replace('/', Path.DirectorySeparatorChar));
        if (File.Exists(path)) return path;
        if (!cas.FileExists((int)id)) { Console.WriteLine($"  missing {id} ({rel})"); return null; }
        Directory.CreateDirectory(Path.GetDirectoryName(path));
        try
        {
            using var s = cas.OpenFile((int)id);
            using var f = File.Create(path);
            s.CopyTo(f);
        }
        catch (Exception e) { Console.WriteLine($"  failed {id} ({rel}): {e.Message}"); return null; }
        Console.WriteLine($"  {kind,-5} {id,9} {rel}");
        return path;
    }

    static List<(string, uint)> ReadChunks(string m2)
    {
        var refs = new List<(string, uint)>();
        using var r = new BinaryReader(File.OpenRead(m2));
        while (r.BaseStream.Position + 8 <= r.BaseStream.Length)
        {
            string tag = Encoding.ASCII.GetString(r.ReadBytes(4));
            uint size = r.ReadUInt32();
            long end = r.BaseStream.Position + size;
            switch (tag)
            {
                case "SFID": for (int i = 0; i < size / 4; i++) refs.Add(("skin", r.ReadUInt32())); break;
                case "TXID": for (int i = 0; i < size / 4; i++) { uint t = r.ReadUInt32(); if (t != 0) refs.Add(("blp", t)); } break;
                case "AFID": for (int i = 0; i < size / 8; i++) { r.ReadUInt32(); uint a = r.ReadUInt32(); if (a != 0) refs.Add(("anim", a)); } break;
                case "SKID": refs.Add(("skel", r.ReadUInt32())); break;
                case "BFID": for (int i = 0; i < size / 4; i++) refs.Add(("bone", r.ReadUInt32())); break;
                case "PFID": refs.Add(("phys", r.ReadUInt32())); break;
            }
            Console.WriteLine($"chunk {tag} {size}");
            r.BaseStream.Position = end;
        }
        return refs;
    }
}
